import json
from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .geo import (
    ALLOWED_INTERVALS_MILES,
    cumulative_miles,
    haversine_miles,
    sample_checkpoints,
    simplify,
    slice_path,
)
from .recommend import explain, rank_routes, summarize_route
from .risk import classify_checkpoint, risk_score
from .routing.base import RoutingError
from .routing.geocode import HereGeocoder
from .routing.here import HereRouter
from .simulation import SimulatedWeather
from .weather import OpenMeteo, WeatherError


def health(request):
    return JsonResponse({"status": "ok"})


def get_geocoder():
    return HereGeocoder(settings.HERE_API_KEY)


def get_router():
    return HereRouter(settings.HERE_API_KEY)


def get_weather():
    return OpenMeteo(cache=cache)


# Heatmap: sample each route this often, forecast this many hours ahead
CORRIDOR_MAX_POINTS_PER_ROUTE = 120
HEATMAP_HOURS = 48
MAX_HEATMAP_POINTS = 1500
MAX_ETA_OFFSET_S = 7 * 24 * 3600
# Route lines sent to the map are simplified. Short trips get zoomed in close, so
# they keep more detail: about 2 m of the real road for a short trip, growing to
# about 7 m for a long one. That stays under a pixel or two even zoomed to street level.
# Closer than this, origin and destination count as the same place (no trip to plan)
MIN_TRIP_MILES = 0.1
LINE_TOLERANCE_MIN_DEG = 0.00002
LINE_TOLERANCE_MAX_DEG = 0.00006


class BadRequest(Exception):
    pass


def _parse_place(value, name):
    """A place is typed text, or a picked place: {"label", "lng", "lat"}."""
    if isinstance(value, dict):
        try:
            lng, lat = float(value["lng"]), float(value["lat"])
        except (KeyError, TypeError, ValueError):
            raise BadRequest(f"{name} must have a numeric lng and lat") from None
        if not (-180 <= lng <= 180 and -90 <= lat <= 90):
            raise BadRequest(f"{name} has an invalid coordinate")
        return {"label": str(value.get("label") or f"{lat:.4f}, {lng:.4f}"), "lng": lng, "lat": lat}
    text = str(value or "").strip()
    if not text:
        raise BadRequest("origin and destination are required")
    return text


def _resolve(geocoder, place):
    """(lng, lat, label) for a place, geocoding only when it is typed text."""
    if isinstance(place, dict):
        return place["lng"], place["lat"], place["label"]
    return geocoder.geocode(place)


def _parse_time(value):
    """An ISO 8601 time as an aware datetime (UTC when no zone is given)."""
    when = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def _parse_trip(body):
    """Validate the request body; return (origin, destination, departure, load_lb, interval).

    origin and destination are typed text or picked places (see `_parse_place`).
    """
    origin = _parse_place(body.get("origin"), "origin")
    destination = _parse_place(body.get("destination"), "destination")

    try:
        departure = _parse_time(body.get("departure", ""))
    except ValueError:
        raise BadRequest("departure must be an ISO 8601 date and time") from None

    try:
        load_lb = float(body.get("load_lb"))
    except (TypeError, ValueError):
        raise BadRequest("load_lb must be a number") from None
    if load_lb < 0:
        raise BadRequest("load_lb must be >= 0")

    interval = body.get("interval_miles", 25)
    if interval not in ALLOWED_INTERVALS_MILES:
        raise BadRequest(f"interval_miles must be one of {list(ALLOWED_INTERVALS_MILES)}")

    return origin, destination, departure, load_lb, interval


def _line_tolerance(route_miles):
    scaled = LINE_TOLERANCE_MAX_DEG * route_miles / 1000
    return min(LINE_TOLERANCE_MAX_DEG, max(LINE_TOLERANCE_MIN_DEG, scaled))


def _corridor_spacing(longest_route_miles):
    """Smallest allowed spacing that keeps a route to a sensible number of points."""
    for spacing in ALLOWED_INTERVALS_MILES:
        if longest_route_miles / spacing <= CORRIDOR_MAX_POINTS_PER_ROUTE:
            return spacing
    return ALLOWED_INTERVALS_MILES[-1]


def _corridor(coords, duration_s, spacing):
    """Points along one route for the weather heatmap: [lng, lat, seconds after departure]."""
    return [
        [round(c.lng, 5), round(c.lat, 5), round(c.eta_offset_s)]
        for c in sample_checkpoints(coords, duration_s, spacing)
    ]


PLACES_MIN_CHARS = 3
PLACES_CACHE_SECONDS = 60 * 60


@require_GET
def places(request):
    """Places matching what the user has typed, for the origin and destination boxes."""
    query = " ".join(request.GET.get("q", "").split())
    if len(query) < PLACES_MIN_CHARS:
        return JsonResponse({"places": []})
    key = f"places:{query.lower()}"
    found = cache.get(key)
    if found is None:
        try:
            found = get_geocoder().suggest(query)
        except RoutingError as e:
            return JsonResponse({"error": str(e)}, status=502)
        cache.set(key, found, PLACES_CACHE_SECONDS)
    return JsonResponse({"places": found})


@csrf_exempt
@require_POST
def routes(request):
    """Truck routes with weather risk at each checkpoint, ranked best first."""
    try:
        body = json.loads(request.body or b"{}")
        origin_q, destination_q, departure, load_lb, interval = _parse_trip(body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "request body must be JSON"}, status=400)
    except BadRequest as e:
        return JsonResponse({"error": str(e)}, status=400)

    simulated = body.get("simulate") is True
    try:
        storm_start = _parse_time(body.get("storm_start")) if body.get("storm_start") else None
    except ValueError:
        return JsonResponse({"error": "storm_start must be an ISO 8601 date and time"}, status=400)
    try:
        geocoder = get_geocoder()
        o_lng, o_lat, o_label = _resolve(geocoder, origin_q)
        d_lng, d_lat, d_label = _resolve(geocoder, destination_q)
        if haversine_miles((o_lng, o_lat), (d_lng, d_lat)) < MIN_TRIP_MILES:
            return JsonResponse(
                {"error": "Origin and destination are the same place. Pick two different places."},
                status=400,
            )
        found = get_router().routes(
            (o_lng, o_lat),
            (d_lng, d_lat),
            gross_weight_lb=load_lb + settings.TRUCK_TARE_LB,
            departure=departure,
        )
    except RoutingError as e:
        return JsonResponse({"error": str(e)}, status=502)

    sampled = [sample_checkpoints(r.coords, r.duration_s, interval) for r in found]
    asked = [
        (c.lng, c.lat, departure + timedelta(seconds=c.eta_offset_s))
        for checkpoints in sampled
        for c in checkpoints
    ]
    try:
        weather_source = SimulatedWeather(storm_start) if simulated else get_weather()
        forecast = iter(weather_source.forecast(asked))
    except WeatherError as e:
        return JsonResponse({"error": str(e)}, status=502)

    spacing = _corridor_spacing(max(r.distance_miles for r in found))
    built, summaries = [], []
    for i, (route, checkpoints) in enumerate(zip(found, sampled)):
        cumulative = cumulative_miles(route.coords)
        points, segments, risk_segments = [], [], []
        for c in checkpoints:
            weather = next(forecast)
            level = classify_checkpoint(
                weather.wind_mph, weather.rain_in_hr, weather.snow_in_hr, load_lb
            )
            eta = departure + timedelta(seconds=c.eta_offset_s)
            points.append(
                {
                    "lng": round(c.lng, 5),
                    "lat": round(c.lat, 5),
                    "mile": round(c.mile, 1),
                    "segment_miles": round(c.segment_miles, 1),
                    "eta": eta.isoformat(),
                    "wind_mph": round(weather.wind_mph, 1),
                    "gust_mph": round(weather.gust_mph, 1),
                    "rain_in_hr": round(weather.rain_in_hr, 2),
                    "snow_in_hr": round(weather.snow_in_hr, 2),
                    "risk": {"level": int(level), "label": level.label},
                }
            )
            segments.append((level, c.segment_miles))
            if c.segment_miles > 0:
                path = simplify(
                    slice_path(route.coords, cumulative, c.start_mile, c.end_mile),
                    _line_tolerance(route.distance_miles),
                )
                risk_segments.append(
                    {
                        "level": int(level),
                        "coords": [[round(lng, 5), round(lat, 5)] for lng, lat in path],
                    }
                )

        summary = summarize_route(segments, route.duration_s)
        summaries.append(summary)
        built.append(
            {
                "id": i,
                "distance_miles": round(route.distance_miles, 1),
                "duration_s": round(route.duration_s),
                "arrival": (departure + timedelta(seconds=route.duration_s)).isoformat(),
                "segments": risk_segments,
                "checkpoints": points,
                "corridor": _corridor(route.coords, route.duration_s, spacing),
                "risk": {
                    "avg": round(summary.avg_risk, 2),
                    "no_travel_miles": round(summary.no_travel_miles, 1),
                    "severe_miles": round(summary.severe_miles, 1),
                    "high_miles": round(summary.high_miles, 1),
                    "miles_by_level": {k: round(v, 1) for k, v in summary.miles_by_level.items()},
                },
            }
        )

    order = rank_routes(summaries)
    reason = explain(summaries[order[0]], summaries[order[1]] if len(order) > 1 else None)
    result = []
    for rank, index in enumerate(order):
        built[index]["rank"] = rank
        result.append(built[index])

    return JsonResponse(
        {
            "origin": {"label": o_label, "lng": o_lng, "lat": o_lat},
            "destination": {"label": d_label, "lng": d_lng, "lat": d_lat},
            "departure": departure.isoformat(),
            "interval_miles": interval,
            "simulated": simulated,
            "corridor_spacing_miles": spacing,
            "recommended_id": result[0]["id"],
            "recommendation_reason": reason,
            "routes": result,
        }
    )


def _parse_points(points):
    """Validate [lng, lat] or [lng, lat, eta_offset_s] entries; return (lng, lat, offset)."""
    if not isinstance(points, list) or not points:
        raise BadRequest("points must be a non-empty list of [lng, lat, eta_offset_s]")
    if len(points) > MAX_HEATMAP_POINTS:
        raise BadRequest(f"at most {MAX_HEATMAP_POINTS} points are allowed")
    parsed = []
    for point in points:
        if not isinstance(point, list) or len(point) not in (2, 3):
            raise BadRequest("each point must be [lng, lat] or [lng, lat, eta_offset_s]")
        try:
            lng, lat, offset = (float(v) for v in (*point, 0)[:3])
        except (TypeError, ValueError):
            raise BadRequest("points must contain only numbers") from None
        if not (-180 <= lng <= 180 and -90 <= lat <= 90):
            raise BadRequest("points contain an invalid coordinate")
        if not 0 <= offset <= MAX_ETA_OFFSET_S:
            raise BadRequest("eta_offset_s must be between 0 and 7 days")
        parsed.append((lng, lat, offset))
    return parsed


def _parse_heatmap(body):
    points = _parse_points(body.get("points"))

    # Reuse the trip validation for departure and load
    _, _, departure, load_lb, _ = _parse_trip({**body, "origin": "-", "destination": "-"})
    return points, departure, load_lb


@csrf_exempt
@require_POST
def heatmap(request):
    """Weather along the corridor for each departure hour, 0 to 48.

    Each point is read at the time the truck would reach it, not at departure.
    """
    try:
        body = json.loads(request.body or b"{}")
        points, departure, load_lb = _parse_heatmap(body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "request body must be JSON"}, status=400)
    except BadRequest as e:
        return JsonResponse({"error": str(e)}, status=400)

    try:
        weather_source = SimulatedWeather() if body.get("simulate") is True else get_weather()
        series = weather_source.series(points, departure, HEATMAP_HOURS)
    except WeatherError as e:
        return JsonResponse({"error": str(e)}, status=502)

    return JsonResponse(
        {
            "start": departure.isoformat(),
            "hours": HEATMAP_HOURS,
            "max_score": 4,
            "points": [
                {
                    "lng": lng,
                    "lat": lat,
                    "eta_offset_s": round(offset),
                    "scores": [
                        round(risk_score(w.wind_mph, w.rain_in_hr, w.snow_in_hr, load_lb), 2)
                        for w in hourly
                    ],
                }
                for (lng, lat, offset), hourly in zip(points, series)
            ],
        }
    )

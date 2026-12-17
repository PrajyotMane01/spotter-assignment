import json
from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .geo import ALLOWED_INTERVALS_MILES, cumulative_miles, sample_checkpoints, slice_path
from .recommend import explain, rank_routes, summarize_route
from .risk import classify_checkpoint
from .routing.base import RoutingError
from .routing.geocode import HereGeocoder
from .routing.here import HereRouter
from .weather import OpenMeteo, WeatherError


def health(request):
    return JsonResponse({"status": "ok"})


def get_geocoder():
    return HereGeocoder(settings.HERE_API_KEY)


def get_router():
    return HereRouter(settings.HERE_API_KEY)


def get_weather():
    return OpenMeteo()


class BadRequest(Exception):
    pass


def _parse_trip(body):
    """Validate the request body; return (origin, destination, departure, load_lb, interval)."""
    origin = str(body.get("origin", "")).strip()
    destination = str(body.get("destination", "")).strip()
    if not origin or not destination:
        raise BadRequest("origin and destination are required")

    try:
        departure = datetime.fromisoformat(str(body.get("departure", "")).replace("Z", "+00:00"))
    except ValueError:
        raise BadRequest("departure must be an ISO 8601 date and time") from None
    if departure.tzinfo is None:
        departure = departure.replace(tzinfo=timezone.utc)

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

    try:
        geocoder = get_geocoder()
        o_lng, o_lat, o_label = geocoder.geocode(origin_q)
        d_lng, d_lat, d_label = geocoder.geocode(destination_q)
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
        forecast = iter(get_weather().forecast(asked))
    except WeatherError as e:
        return JsonResponse({"error": str(e)}, status=502)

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
                path = slice_path(route.coords, cumulative, c.start_mile, c.end_mile)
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
            "recommended_id": result[0]["id"],
            "recommendation_reason": reason,
            "routes": result,
        }
    )

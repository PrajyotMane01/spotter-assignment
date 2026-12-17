import json
from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .geo import ALLOWED_INTERVALS_MILES, sample_checkpoints
from .routing.base import RoutingError
from .routing.geocode import HereGeocoder
from .routing.here import HereRouter


def health(request):
    return JsonResponse({"status": "ok"})


def get_geocoder():
    return HereGeocoder(settings.HERE_API_KEY)


def get_router():
    return HereRouter(settings.HERE_API_KEY)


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
    """Truck routes with checkpoints (weather risk is added in a later step)."""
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

    result = []
    for i, route in enumerate(found):
        checkpoints = sample_checkpoints(route.coords, route.duration_s, interval)
        result.append(
            {
                "id": i,
                "distance_miles": round(route.distance_miles, 1),
                "duration_s": round(route.duration_s),
                "arrival": (departure + timedelta(seconds=route.duration_s)).isoformat(),
                "geometry": [[round(lng, 5), round(lat, 5)] for lng, lat in route.coords],
                "checkpoints": [
                    {
                        "lng": c.lng,
                        "lat": c.lat,
                        "mile": round(c.mile, 1),
                        "eta": (departure + timedelta(seconds=c.eta_offset_s)).isoformat(),
                        "segment_miles": round(c.segment_miles, 2),
                    }
                    for c in checkpoints
                ],
            }
        )

    return JsonResponse(
        {
            "origin": {"label": o_label, "lng": o_lng, "lat": o_lat},
            "destination": {"label": d_label, "lng": d_lng, "lat": d_lat},
            "departure": departure.isoformat(),
            "interval_miles": interval,
            "routes": result,
        }
    )

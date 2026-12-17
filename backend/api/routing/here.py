"""HERE Routing v8 truck routing."""

import json
import urllib.error
import urllib.parse
import urllib.request

from . import polyline
from .base import Route, RoutingError

URL = "https://router.hereapi.com/v8/routes"
METERS_PER_MILE = 1609.344
KG_PER_LB = 0.45359237
# Extra alternatives HERE may return beyond the primary route (max 6)
ALTERNATIVES = 2
TIMEOUT_S = 30


def _http_get_json(url):
    with urllib.request.urlopen(url, timeout=TIMEOUT_S) as response:
        return json.load(response)


class HereRouter:
    def __init__(self, api_key, fetch=_http_get_json):
        if not api_key:
            raise RoutingError("HERE_API_KEY is not set")
        self._api_key = api_key
        self._fetch = fetch

    def routes(self, origin, destination, gross_weight_lb, departure=None):
        """Up to 3 truck routes. Origin and destination are (lng, lat).

        `gross_weight_lb` is the full vehicle weight, used by HERE to avoid
        roads and bridges the truck is not allowed on.
        """
        params = {
            "transportMode": "truck",
            "origin": f"{origin[1]},{origin[0]}",  # HERE wants lat,lng
            "destination": f"{destination[1]},{destination[0]}",
            "return": "summary,polyline",
            "alternatives": ALTERNATIVES,
            "vehicle[grossWeight]": round(gross_weight_lb * KG_PER_LB),
            "apiKey": self._api_key,
        }
        if departure is not None:
            params["departureTime"] = departure.isoformat(timespec="seconds")

        try:
            data = self._fetch(f"{URL}?{urllib.parse.urlencode(params)}")
        except urllib.error.HTTPError as e:
            raise RoutingError(f"HERE routing failed (HTTP {e.code})") from None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            raise RoutingError("HERE routing is unreachable") from None

        routes = [self._parse(route) for route in data.get("routes", [])]
        if not routes:
            raise RoutingError("No truck route found between these locations")
        return routes

    @staticmethod
    def _parse(route):
        coords = []
        distance_m = duration_s = 0
        for section in route["sections"]:
            points = polyline.decode(section["polyline"])
            if coords and points and coords[-1] == points[0]:
                points = points[1:]  # sections share their joining point
            coords.extend(points)
            distance_m += section["summary"]["length"]
            duration_s += section["summary"]["duration"]
        return Route(coords, distance_m / METERS_PER_MILE, duration_s)

"""HERE geocoding: turn an address into coordinates."""

import json
import urllib.error
import urllib.parse

from .base import RoutingError
from .here import _http_get_json

URL = "https://geocode.search.hereapi.com/v1/geocode"


class HereGeocoder:
    def __init__(self, api_key, fetch=_http_get_json):
        if not api_key:
            raise RoutingError("HERE_API_KEY is not set")
        self._api_key = api_key
        self._fetch = fetch

    def geocode(self, query):
        """Return (lng, lat, label) for the best US match."""
        items = self._search(query, 1)
        if not items:
            raise RoutingError(f"Could not find a location for '{query}'")
        item = items[0]
        return item["position"]["lng"], item["position"]["lat"], item["title"]

    def suggest(self, query, limit=5):
        """Up to `limit` US matches for what the user has typed so far, best first."""
        return [
            {"label": item["title"], "lng": item["position"]["lng"], "lat": item["position"]["lat"]}
            for item in self._search(query, limit)
            if "position" in item
        ]

    def _search(self, query, limit):
        params = {
            "q": query,
            "in": "countryCode:USA",
            "limit": limit,
            "apiKey": self._api_key,
        }
        try:
            data = self._fetch(f"{URL}?{urllib.parse.urlencode(params)}")
        except urllib.error.HTTPError as e:
            raise RoutingError(f"HERE geocoding failed (HTTP {e.code})") from None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            raise RoutingError("HERE geocoding is unreachable") from None
        return data.get("items", [])

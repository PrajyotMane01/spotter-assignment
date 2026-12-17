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
        params = {
            "q": query,
            "in": "countryCode:USA",
            "limit": 1,
            "apiKey": self._api_key,
        }
        try:
            data = self._fetch(f"{URL}?{urllib.parse.urlencode(params)}")
        except urllib.error.HTTPError as e:
            raise RoutingError(f"HERE geocoding failed (HTTP {e.code})") from None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            raise RoutingError("HERE geocoding is unreachable") from None

        items = data.get("items", [])
        if not items:
            raise RoutingError(f"Could not find a location for '{query}'")
        item = items[0]
        return item["position"]["lng"], item["position"]["lat"], item["title"]

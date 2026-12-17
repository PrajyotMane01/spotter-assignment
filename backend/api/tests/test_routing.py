import urllib.error
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

from django.test import SimpleTestCase

from api.routing import polyline
from api.routing.base import RoutingError
from api.routing.here import HereRouter

_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


def _encode_value(value, signed):
    if signed:
        value = ~(value << 1) if value < 0 else value << 1
    chars = []
    while value > 0x1F:
        chars.append(_ALPHABET[(value & 0x1F) | 0x20])
        value >>= 5
    chars.append(_ALPHABET[value])
    return "".join(chars)


def encode(coords, precision=5):
    """Test helper: encode (lng, lat) pairs as a HERE flexible polyline."""
    out = _encode_value(1, False) + _encode_value(precision, False)
    scale = 10**precision
    last_lat = last_lng = 0
    for lng, lat in coords:
        lat_i, lng_i = round(lat * scale), round(lng * scale)
        out += _encode_value(lat_i - last_lat, True) + _encode_value(lng_i - last_lng, True)
        last_lat, last_lng = lat_i, lng_i
    return out


PATH = [(-87.98, 41.67), (-88.05, 41.60), (-88.22, 41.43)]


class PolylineTests(SimpleTestCase):
    def test_round_trip(self):
        decoded = polyline.decode(encode(PATH))
        self.assertEqual(len(decoded), len(PATH))
        for (lng, lat), (e_lng, e_lat) in zip(decoded, PATH):
            self.assertAlmostEqual(lng, e_lng, places=5)
            self.assertAlmostEqual(lat, e_lat, places=5)

    def test_negative_and_long_deltas(self):
        path = [(-179.5, -85.0), (179.5, 85.0), (0.0, 0.0)]
        for (lng, lat), (e_lng, e_lat) in zip(polyline.decode(encode(path)), path):
            self.assertAlmostEqual(lng, e_lng, places=5)
            self.assertAlmostEqual(lat, e_lat, places=5)

    def test_rejects_garbage(self):
        with self.assertRaises(ValueError):
            polyline.decode("!!!")


def fake_response(*paths):
    return {
        "routes": [
            {
                "sections": [
                    {
                        "polyline": encode(path),
                        "summary": {"length": 48280.32, "duration": 2400},  # 30 mi
                    }
                ]
            }
            for path in paths
        ]
    }


class HereRouterTests(SimpleTestCase):
    def test_parses_routes(self):
        router = HereRouter("key", fetch=lambda url: fake_response(PATH, PATH, PATH))
        routes = router.routes((-87.98, 41.67), (-88.22, 41.43), 77_000)
        self.assertEqual(len(routes), 3)
        self.assertAlmostEqual(routes[0].distance_miles, 30.0, places=3)
        self.assertEqual(routes[0].duration_s, 2400)
        self.assertAlmostEqual(routes[0].coords[0][0], -87.98, places=5)

    def test_request_parameters(self):
        seen = {}

        def fetch(url):
            seen["url"] = url
            return fake_response(PATH)

        departure = datetime(2026, 12, 18, 6, 30, tzinfo=timezone.utc)
        HereRouter("secret", fetch=fetch).routes(
            (-87.98, 41.67), (-88.22, 41.43), 77_000, departure
        )
        parsed = urlparse(seen["url"])
        q = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        self.assertEqual(parsed.netloc, "router.hereapi.com")
        self.assertEqual(q["transportMode"], "truck")
        self.assertEqual(q["origin"], "41.67,-87.98")  # lat,lng
        self.assertEqual(q["destination"], "41.43,-88.22")
        self.assertEqual(q["vehicle[grossWeight]"], "34927")  # 77,000 lb in kg
        self.assertEqual(q["alternatives"], "2")
        self.assertEqual(q["departureTime"], "2026-12-18T06:30:00+00:00")

    def test_multiple_sections_are_joined(self):
        a, b = PATH[:2], PATH[1:]
        response = {
            "routes": [
                {
                    "sections": [
                        {"polyline": encode(a), "summary": {"length": 1609.344, "duration": 60}},
                        {"polyline": encode(b), "summary": {"length": 1609.344, "duration": 60}},
                    ]
                }
            ]
        }
        route = HereRouter("k", fetch=lambda url: response).routes((0, 0), (1, 1), 1000)[0]
        self.assertEqual(len(route.coords), 3)  # shared point not repeated
        self.assertAlmostEqual(route.distance_miles, 2.0)
        self.assertEqual(route.duration_s, 120)

    def test_no_routes(self):
        router = HereRouter("k", fetch=lambda url: {"routes": []})
        with self.assertRaises(RoutingError):
            router.routes((0, 0), (1, 1), 1000)

    def test_http_error_does_not_leak_key(self):
        def fetch(url):
            raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)

        with self.assertRaises(RoutingError) as ctx:
            HereRouter("secret-key", fetch=fetch).routes((0, 0), (1, 1), 1000)
        self.assertIn("401", str(ctx.exception))
        self.assertNotIn("secret-key", str(ctx.exception))

    def test_missing_key(self):
        with self.assertRaises(RoutingError):
            HereRouter("")


class HereGeocoderTests(SimpleTestCase):
    ITEMS = {
        "items": [
            {"title": "Joliet, IL, United States", "position": {"lat": 41.52, "lng": -88.08}},
            {"title": "Joliet, MT, United States", "position": {"lat": 45.48, "lng": -108.97}},
            {"title": "No position here"},
        ]
    }

    def geocoder(self):
        from api.routing.geocode import HereGeocoder

        self.urls = []

        def fetch(url):
            self.urls.append(url)
            return self.ITEMS

        return HereGeocoder("key", fetch=fetch)

    def test_suggest_returns_label_and_position(self):
        places = self.geocoder().suggest("Joliet", limit=5)
        self.assertEqual(places[0], {"label": "Joliet, IL, United States", "lng": -88.08, "lat": 41.52})
        self.assertEqual(len(places), 2)  # the item without a position is dropped
        self.assertIn("limit=5", self.urls[0])
        self.assertIn("countryCode%3AUSA", self.urls[0])

    def test_geocode_still_returns_best_match(self):
        self.assertEqual(self.geocoder().geocode("Joliet"), (-88.08, 41.52, "Joliet, IL, United States"))

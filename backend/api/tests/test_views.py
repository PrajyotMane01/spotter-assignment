import json
from unittest.mock import patch

from django.test import TestCase

from api.routing.base import Route, RoutingError

LINE = [(-88.0, 41.5), (-87.0, 41.5)]  # about 52 miles east


class FakeGeocoder:
    def geocode(self, query):
        if query == "nowhere":
            raise RoutingError("Could not find a location for 'nowhere'")
        return (-88.0, 41.5, query + ", IL") if query == "A" else (-87.0, 41.5, query + ", IL")


class FakeRouter:
    def __init__(self):
        self.calls = []

    def routes(self, origin, destination, gross_weight_lb, departure=None):
        self.calls.append((origin, destination, gross_weight_lb, departure))
        return [Route(LINE, 52.0, 3600), Route(LINE, 55.0, 4000)]


class RoutesViewTests(TestCase):
    def post(self, body):
        return self.client.post("/api/routes", json.dumps(body), content_type="application/json")

    def valid(self, **overrides):
        body = {"origin": "A", "destination": "B", "departure": "2026-12-18T12:00:00Z", "load_lb": 42000}
        return {**body, **overrides}

    def setUp(self):
        self.router = FakeRouter()
        for name, obj in (("get_geocoder", FakeGeocoder()), ("get_router", self.router)):
            patcher = patch(f"api.views.{name}", return_value=obj)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_returns_routes_with_checkpoints(self):
        response = self.post(self.valid())
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["origin"]["label"], "A, IL")
        self.assertEqual(len(data["routes"]), 2)
        route = data["routes"][0]
        self.assertEqual(route["geometry"], [list(p) for p in LINE])
        self.assertEqual(route["checkpoints"][0]["mile"], 0)
        self.assertEqual(route["checkpoints"][0]["eta"], "2026-12-18T12:00:00+00:00")
        self.assertEqual(route["checkpoints"][-1]["eta"], "2026-12-18T13:00:00+00:00")
        self.assertEqual(route["arrival"], "2026-12-18T13:00:00+00:00")

    def test_tare_added_to_load_for_routing(self):
        self.post(self.valid(load_lb=42000))
        self.assertEqual(self.router.calls[0][2], 77_000)

    def test_interval_is_respected(self):
        for interval, expected in ((10, 7), (50, 3)):
            with self.subTest(interval=interval):
                data = self.post(self.valid(interval_miles=interval)).json()
                self.assertEqual(len(data["routes"][0]["checkpoints"]), expected)

    def test_validation_errors(self):
        bad = [
            self.valid(origin=""),
            self.valid(destination="  "),
            self.valid(departure="tomorrow"),
            self.valid(load_lb="heavy"),
            self.valid(load_lb=-5),
            self.valid(interval_miles=15),
        ]
        for body in bad:
            with self.subTest(body=body):
                self.assertEqual(self.post(body).status_code, 400)

    def test_invalid_json(self):
        response = self.client.post("/api/routes", "{nope", content_type="application/json")
        self.assertEqual(response.status_code, 400)

    def test_get_not_allowed(self):
        self.assertEqual(self.client.get("/api/routes").status_code, 405)

    def test_unknown_place_is_502_with_message(self):
        response = self.post(self.valid(origin="nowhere"))
        self.assertEqual(response.status_code, 502)
        self.assertIn("nowhere", response.json()["error"])

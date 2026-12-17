import json
from unittest.mock import patch

from django.test import TestCase

from api.routing.base import Route, RoutingError
from api.weather import Weather, WeatherError

CALM = Weather(wind_mph=5, gust_mph=10, rain_in_hr=0, snow_in_hr=0)
STORMY = Weather(wind_mph=40, gust_mph=55, rain_in_hr=0, snow_in_hr=0)  # High, Severe if heavy

# Route 0 runs along latitude 41.5 (calm), route 1 along 42.0 (stormy)
CALM_LINE = [(-88.0, 41.5), (-87.0, 41.5)]  # about 52 miles east
STORMY_LINE = [(-88.0, 42.0), (-87.0, 42.0)]


class FakeGeocoder:
    def geocode(self, query):
        if query == "nowhere":
            raise RoutingError("Could not find a location for 'nowhere'")
        return (-88.0, 41.5, query + ", IL") if query == "A" else (-87.0, 41.5, query + ", IL")


class FakeRouter:
    def __init__(self, routes):
        self.calls = []
        self._routes = routes

    def routes(self, origin, destination, gross_weight_lb, departure=None):
        self.calls.append((origin, destination, gross_weight_lb, departure))
        return self._routes


class FakeWeather:
    """Calm on latitude 41.5, stormy elsewhere. Records what was asked."""

    def __init__(self):
        self.asked = []

    def forecast(self, requests):
        self.asked.extend(requests)
        return [CALM if round(lat, 1) == 41.5 else STORMY for _, lat, _ in requests]


class BrokenWeather:
    def forecast(self, requests):
        raise WeatherError("Weather forecast unavailable: out of range")


class RoutesViewTests(TestCase):
    def post(self, body):
        return self.client.post("/api/routes", json.dumps(body), content_type="application/json")

    def valid(self, **overrides):
        body = {"origin": "A", "destination": "B", "departure": "2026-12-18T12:00:00Z", "load_lb": 42000}
        return {**body, **overrides}

    def use(self, **fakes):
        for name, obj in fakes.items():
            patcher = patch(f"api.views.{name}", return_value=obj)
            patcher.start()
            self.addCleanup(patcher.stop)

    def setUp(self):
        self.router = FakeRouter([Route(STORMY_LINE, 52.0, 3600), Route(CALM_LINE, 55.0, 4000)])
        self.weather = FakeWeather()
        self.use(get_geocoder=FakeGeocoder(), get_router=self.router, get_weather=self.weather)

    def test_response_shape(self):
        response = self.post(self.valid())
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["origin"]["label"], "A, IL")
        self.assertEqual(len(data["routes"]), 2)
        route = data["routes"][0]
        first, last = route["checkpoints"][0], route["checkpoints"][-1]
        self.assertEqual(first["mile"], 0)
        self.assertEqual(first["eta"], "2026-12-18T12:00:00+00:00")
        self.assertEqual(set(first["risk"]), {"level", "label"})
        self.assertIn("wind_mph", first)
        self.assertIn(last["eta"], ("2026-12-18T13:00:00+00:00", "2026-12-18T13:06:40+00:00"))

    def test_calm_route_is_recommended_over_faster_stormy_one(self):
        data = self.post(self.valid()).json()
        # Route 0 (stormy) is faster, but route 1 (calm) has less risk
        self.assertEqual(data["recommended_id"], 1)
        self.assertEqual([r["id"] for r in data["routes"]], [1, 0])  # best first
        self.assertEqual([r["rank"] for r in data["routes"]], [0, 1])
        self.assertIn("Fewest Severe miles", data["recommendation_reason"])  # 40 mph + 42,000 lb

    def test_risk_uses_entered_load(self):
        # 40 mph is High; a load over 40,000 lb makes it Severe
        light = self.post(self.valid(load_lb=10_000)).json()
        heavy = self.post(self.valid(load_lb=45_000)).json()
        by_id = lambda d: {r["id"]: r for r in d["routes"]}
        self.assertEqual(by_id(light)[0]["checkpoints"][0]["risk"]["label"], "High")
        self.assertEqual(by_id(heavy)[0]["checkpoints"][0]["risk"]["label"], "Severe")

    def test_risk_segments_tile_the_route(self):
        route = self.post(self.valid(interval_miles=10)).json()["routes"][0]
        segments = route["segments"]
        self.assertEqual(len(segments), len(route["checkpoints"]))
        for a, b in zip(segments, segments[1:]):
            self.assertEqual(a["coords"][-1], b["coords"][0])  # no gaps

    def test_risk_summary_miles_add_up(self):
        risk = self.post(self.valid()).json()["routes"][0]["risk"]
        self.assertAlmostEqual(sum(risk["miles_by_level"].values()), 52.0, delta=1.0)

    def test_weather_requested_at_each_checkpoint_eta(self):
        self.post(self.valid(interval_miles=25))
        times = {when.isoformat() for _, _, when in self.weather.asked}
        self.assertIn("2026-12-18T12:00:00+00:00", times)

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

    def test_weather_failure_is_502_with_message(self):
        self.use(get_weather=BrokenWeather())
        response = self.post(self.valid())
        self.assertEqual(response.status_code, 502)
        self.assertIn("out of range", response.json()["error"])

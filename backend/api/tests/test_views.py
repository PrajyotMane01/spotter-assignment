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


class FakeSuggestGeocoder(FakeGeocoder):
    def __init__(self):
        self.queries = []

    def suggest(self, query, limit=5):
        self.queries.append(query)
        if query == "broken":
            raise RoutingError("HERE geocoding is unreachable")
        return [{"label": query + ", IL, United States", "lng": -88.0, "lat": 41.5}]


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


class StormStartViewTests(TestCase):
    def test_bad_storm_start_is_a_400_and_a_good_one_is_accepted(self):
        for name, fake in (
            ("get_geocoder", FakeGeocoder()),
            ("get_router", FakeRouter([Route(CALM_LINE, 55.0, 4000)])),
        ):
            patcher = patch(f"api.views.{name}", return_value=fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        body = {"origin": "A", "destination": "B", "departure": "2026-12-20T14:00:00Z", "load_lb": 42000, "simulate": True}
        post = lambda b: self.client.post("/api/routes", json.dumps(b), content_type="application/json")
        self.assertEqual(post({**body, "storm_start": "nonsense"}).status_code, 400)
        self.assertEqual(post({**body, "storm_start": "2026-12-19T14:00:00Z"}).status_code, 200)


class SamePlaceTests(TestCase):
    def test_same_origin_and_destination_is_a_clear_400_and_skips_routing(self):
        router = FakeRouter([Route(CALM_LINE, 55.0, 4000)])
        for name, fake in (("get_geocoder", FakeGeocoder()), ("get_router", router), ("get_weather", FakeWeather())):
            patcher = patch(f"api.views.{name}", return_value=fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        body = {"origin": "A", "destination": "A", "departure": "2026-12-18T12:00:00Z", "load_lb": 42000}
        response = self.client.post("/api/routes", json.dumps(body), content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("same place", response.json()["error"])
        self.assertEqual(router.calls, [])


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

    def test_each_route_has_its_own_corridor(self):
        data = self.post(self.valid()).json()
        self.assertEqual(data["corridor_spacing_miles"], 10)
        for route in data["routes"]:
            # 52 miles at 10 mile spacing: marks at 0, 10, 20, 30, 40, 50 and the end
            self.assertEqual(len(route["corridor"]), 7)
        lats = {round(r["corridor"][0][1], 1) for r in data["routes"]}
        self.assertEqual(lats, {41.5, 42.0})  # separate routes, not merged

    def test_corridor_points_include_eta_offset(self):
        route = self.post(self.valid()).json()["routes"][0]
        offsets = [p[2] for p in route["corridor"]]
        self.assertEqual(offsets[0], 0)
        self.assertEqual(offsets[-1], route["duration_s"])
        self.assertEqual(offsets, sorted(offsets))

    def test_corridor_spacing_grows_for_long_routes(self):
        from api.views import _corridor_spacing

        self.assertEqual(_corridor_spacing(300), 10)
        self.assertEqual(_corridor_spacing(1200), 10)
        self.assertEqual(_corridor_spacing(1300), 25)
        self.assertEqual(_corridor_spacing(3000), 25)
        self.assertEqual(_corridor_spacing(3100), 50)
        self.assertEqual(_corridor_spacing(99_999), 50)

    def test_weather_failure_is_502_with_message(self):
        self.use(get_weather=BrokenWeather())
        response = self.post(self.valid())
        self.assertEqual(response.status_code, 502)
        self.assertIn("out of range", response.json()["error"])


class FakeSeriesWeather:
    """Calm for 2 hours, then 40 mph wind. Records the request."""

    def __init__(self):
        self.args = None

    def series(self, points, start, hours):
        self.args = (points, start, hours)
        calm = Weather(5, 8, 0, 0)
        windy = Weather(40, 50, 0, 0)
        return [[calm, calm, windy] + [windy] * (hours - 2) for _ in points]


class HeatmapViewTests(TestCase):
    def post(self, body):
        return self.client.post("/api/heatmap", json.dumps(body), content_type="application/json")

    def valid(self, **overrides):
        body = {
            "points": [[-88.0, 41.5], [-87.0, 41.6]],
            "departure": "2026-12-18T12:00:00Z",
            "load_lb": 42000,
        }
        return {**body, **overrides}

    def setUp(self):
        self.fake = FakeSeriesWeather()
        patcher = patch("api.views.get_weather", return_value=self.fake)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_scores_for_every_point_and_hour(self):
        data = self.post(self.valid()).json()
        self.assertEqual(data["hours"], 48)
        self.assertEqual(len(data["points"]), 2)
        scores = data["points"][0]["scores"]
        self.assertEqual(len(scores), 49)
        self.assertLess(scores[0], 1)  # calm: Low band
        self.assertGreaterEqual(scores[2], 3)  # 40 mph with 42,000 lb is Severe
        self.assertEqual(data["points"][0]["lng"], -88.0)

    def test_uses_entered_load(self):
        light = self.post(self.valid(load_lb=10_000)).json()["points"][0]["scores"][2]
        heavy = self.post(self.valid(load_lb=45_000)).json()["points"][0]["scores"][2]
        self.assertLess(light, 3)
        self.assertGreaterEqual(heavy, 3)

    def test_points_carry_their_eta_to_the_weather_lookup(self):
        self.post(self.valid(points=[[-88.0, 41.5, 7200], [-87.0, 41.6]]))
        asked = self.fake.args[0]
        self.assertEqual([p[2] for p in asked], [7200, 0])  # missing offset means 0

    def test_response_echoes_eta_offset(self):
        data = self.post(self.valid(points=[[-88.0, 41.5, 7200]])).json()
        self.assertEqual(data["points"][0]["eta_offset_s"], 7200)

    def test_starts_at_departure(self):
        self.post(self.valid())
        self.assertEqual(self.fake.args[1].isoformat(), "2026-12-18T12:00:00+00:00")
        self.assertEqual(self.fake.args[2], 48)

    def test_validation_errors(self):
        bad = [
            self.valid(points=[]),
            self.valid(points="nope"),
            self.valid(points=[[1, 2, 3, 4]]),
            self.valid(points=[[-88.0, 41.5, -1]]),
            self.valid(points=[[-88.0, 41.5, 99_999_999]]),
            self.valid(points=[["a", "b"]]),
            self.valid(points=[[500, 0]]),
            self.valid(points=[[-88.0, 41.5]] * 1501),
            self.valid(departure="soon"),
            self.valid(load_lb=-1),
        ]
        for body in bad:
            with self.subTest(body=str(body)[:60]):
                self.assertEqual(self.post(body).status_code, 400)

    def test_weather_failure_is_502(self):
        patcher = patch("api.views.get_weather", return_value=BrokenSeries())
        patcher.start()
        self.addCleanup(patcher.stop)
        self.assertEqual(self.post(self.valid()).status_code, 502)


class BrokenSeries:
    def series(self, points, start, hours):
        raise WeatherError("Weather forecast unavailable: out of range")



class SimulatedViewTests(TestCase):
    """The simulate flag swaps in made-up weather and never calls the real service."""

    post = RoutesViewTests.post
    valid = RoutesViewTests.valid
    use = RoutesViewTests.use

    def setUp(self):
        self.weather = FakeWeather()
        router = FakeRouter([Route(STORMY_LINE, 52.0, 3600), Route(CALM_LINE, 55.0, 4000)])
        self.use(get_geocoder=FakeGeocoder(), get_router=router, get_weather=self.weather)

    def test_simulate_does_not_call_real_weather(self):
        response = self.post(self.valid(simulate=True))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["simulated"])
        self.assertEqual(self.weather.asked, [])

    def test_real_weather_by_default(self):
        self.assertFalse(self.post(self.valid()).json()["simulated"])

    def test_points_carry_segment_miles(self):
        route = self.post(self.valid()).json()["routes"][0]
        self.assertTrue(all(p["segment_miles"] >= 0 for p in route["checkpoints"]))
        self.assertGreater(sum(p["segment_miles"] for p in route["checkpoints"]), 0)


class PlacesViewTests(TestCase):
    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.geocoder = FakeSuggestGeocoder()
        patcher = patch("api.views.get_geocoder", return_value=self.geocoder)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_returns_matches(self):
        body = self.client.get("/api/places", {"q": "Joliet"}).json()
        self.assertEqual(body["places"][0]["label"], "Joliet, IL, United States")
        self.assertEqual(set(body["places"][0]), {"label", "lng", "lat"})

    def test_short_queries_are_not_looked_up(self):
        for q in ("", "Jo", "  a "):
            with self.subTest(q=q):
                self.assertEqual(self.client.get("/api/places", {"q": q}).json(), {"places": []})
        self.assertEqual(self.geocoder.queries, [])

    def test_repeated_query_is_cached(self):
        self.client.get("/api/places", {"q": "Joliet"})
        self.client.get("/api/places", {"q": "  joliet "})
        self.assertEqual(len(self.geocoder.queries), 1)

    def test_geocoder_failure_is_502(self):
        response = self.client.get("/api/places", {"q": "broken"})
        self.assertEqual(response.status_code, 502)
        self.assertIn("unreachable", response.json()["error"])

    def test_post_not_allowed(self):
        self.assertEqual(self.client.post("/api/places").status_code, 405)


class PickedPlaceTests(TestCase):
    """A place picked from the suggestions is used as is, without geocoding again."""

    def setUp(self):
        self.router = FakeRouter([Route(CALM_LINE, 52.0, 3600)])
        self.geocoder = FakeGeocoder()
        for name, obj in dict(get_geocoder=self.geocoder, get_router=self.router, get_weather=FakeWeather()).items():
            patcher = patch(f"api.views.{name}", return_value=obj)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.geocoder.geocode = lambda q: self.fail(f"geocoded {q!r}")

    def post(self, **overrides):
        body = {
            "origin": {"label": "Lemont, IL, United States", "lng": -88.0, "lat": 41.5},
            "destination": {"label": "Channahon, IL, United States", "lng": -87.0, "lat": 41.5},
            "departure": "2026-12-18T12:00:00Z",
            "load_lb": 42000,
            **overrides,
        }
        return self.client.post("/api/routes", json.dumps(body), content_type="application/json")

    def test_picked_places_skip_geocoding(self):
        response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["origin"]["label"], "Lemont, IL, United States")
        self.assertEqual(self.router.calls[0][:2], ((-88.0, 41.5), (-87.0, 41.5)))

    def test_bad_picked_place_is_400(self):
        for origin in ({"label": "x"}, {"lng": "a", "lat": 1}, {"lng": 500, "lat": 1}):
            with self.subTest(origin=origin):
                self.assertEqual(self.post(origin=origin).status_code, 400)


class LineToleranceTests(TestCase):
    def test_short_trips_keep_detail_long_trips_simplify_more(self):
        from api.views import LINE_TOLERANCE_MAX_DEG, LINE_TOLERANCE_MIN_DEG, _line_tolerance

        self.assertEqual(_line_tolerance(5), LINE_TOLERANCE_MIN_DEG)
        self.assertEqual(_line_tolerance(5000), LINE_TOLERANCE_MAX_DEG)
        self.assertLess(_line_tolerance(200), _line_tolerance(800))

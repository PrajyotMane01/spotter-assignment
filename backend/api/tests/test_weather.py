import urllib.error
from datetime import datetime, timedelta, timezone
from io import BytesIO
from urllib.parse import parse_qs, urlparse

from django.test import SimpleTestCase

from api.weather import OpenMeteo, WeatherError

UTC = timezone.utc
NOON = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)


def hourly(day="2026-12-18", **overrides):
    """A full day of hourly data; overrides map variable -> {hour: value}."""
    data = {"time": [f"{day}T{h:02d}:00" for h in range(24)]}
    for name in ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall"):
        data[name] = [overrides.get(name, {}).get(h, 0.0) for h in range(24)]
    return {"hourly": data}


class OpenMeteoTests(SimpleTestCase):
    def test_reads_matching_hour_and_converts(self):
        response = hourly(
            wind_speed_10m={12: 30.0},
            wind_gusts_10m={12: 45.0},
            rain={12: 0.1},
            showers={12: 0.05},
            snowfall={12: 0.4},
        )
        (w,) = OpenMeteo(fetch=lambda url: response).forecast([(-88.0, 41.5, NOON)])
        self.assertEqual((w.wind_mph, w.gust_mph), (30.0, 45.0))
        self.assertAlmostEqual(w.rain_in_hr, 0.15)  # rain + showers
        self.assertEqual(w.snow_in_hr, 0.4)

    def test_eta_rounds_to_nearest_hour(self):
        response = hourly(wind_speed_10m={12: 10.0, 13: 20.0})
        fetch = lambda url: response
        before = OpenMeteo(fetch).forecast([(-88, 41.5, NOON + timedelta(minutes=29))])[0]
        after = OpenMeteo(fetch).forecast([(-88, 41.5, NOON + timedelta(minutes=30))])[0]
        self.assertEqual(before.wind_mph, 10.0)
        self.assertEqual(after.wind_mph, 20.0)

    def test_timezone_aware_times_are_converted_to_utc(self):
        central = timezone(timedelta(hours=-6))
        response = hourly(wind_speed_10m={12: 7.0})
        eta = datetime(2026, 12, 18, 6, 0, tzinfo=central)  # 12:00 UTC
        self.assertEqual(OpenMeteo(lambda url: response).forecast([(-88, 41.5, eta)])[0].wind_mph, 7.0)

    def test_one_batched_request_with_units_and_dates(self):
        seen = []

        def fetch(url):
            seen.append(url)
            return [hourly(), hourly(), hourly()]

        requests = [(-88.0, 41.5, NOON), (-87.5, 41.6, NOON), (-87.0, 41.7, NOON)]
        self.assertEqual(len(OpenMeteo(fetch).forecast(requests)), 3)
        self.assertEqual(len(seen), 1)
        q = {k: v[0] for k, v in parse_qs(urlparse(seen[0]).query).items()}
        self.assertEqual(q["wind_speed_unit"], "mph")
        self.assertEqual(q["precipitation_unit"], "inch")
        self.assertEqual(q["timezone"], "UTC")
        self.assertEqual(q["latitude"].count(","), 2)
        self.assertEqual(q["start_date"], "2026-12-18")

    def test_nearby_points_share_one_location(self):
        seen = []

        def fetch(url):
            seen.append(url)
            return hourly()

        OpenMeteo(fetch).forecast([(-88.001, 41.501, NOON), (-88.002, 41.502, NOON)])
        q = parse_qs(urlparse(seen[0]).query)
        self.assertEqual(q["latitude"], ["41.5"])

    def test_date_range_covers_all_etas(self):
        seen = []

        def fetch(url):
            seen.append(url)
            two_days = hourly()
            for name, values in hourly("2026-12-19")["hourly"].items():
                two_days["hourly"][name] += values
            return two_days

        OpenMeteo(fetch).forecast([(-88, 41.5, NOON), (-88, 41.5, NOON + timedelta(days=1))])
        q = parse_qs(urlparse(seen[0]).query)
        self.assertEqual((q["start_date"][0], q["end_date"][0]), ("2026-12-18", "2026-12-19"))

    def test_missing_hour_is_an_error(self):
        with self.assertRaises(WeatherError):
            OpenMeteo(lambda url: hourly()).forecast([(-88, 41.5, NOON + timedelta(days=3))])

    def test_null_values_are_an_error(self):
        response = hourly()
        response["hourly"]["rain"][12] = None
        with self.assertRaises(WeatherError):
            OpenMeteo(lambda url: response).forecast([(-88, 41.5, NOON)])

    def test_out_of_range_reason_is_surfaced(self):
        body = BytesIO(b'{"error":true,"reason":"start_date is out of allowed range"}')

        def fetch(url):
            raise urllib.error.HTTPError(url, 400, "Bad Request", {}, body)

        with self.assertRaises(WeatherError) as ctx:
            OpenMeteo(fetch).forecast([(-88, 41.5, NOON)])
        self.assertIn("out of allowed range", str(ctx.exception))

    def test_unreachable_service(self):
        def fetch(url):
            raise urllib.error.URLError("down")

        with self.assertRaises(WeatherError):
            OpenMeteo(fetch).forecast([(-88, 41.5, NOON)])

    def test_no_requests(self):
        self.assertEqual(OpenMeteo(fetch=None).forecast([]), [])


class SeriesTests(SimpleTestCase):
    def two_days(self, **overrides):
        data = hourly(**{k: {h: v for h, v in d.items() if h < 24} for k, d in overrides.items()})
        for name, values in hourly("2026-12-19")["hourly"].items():
            data["hourly"][name] += values
        return data

    def test_returns_hours_plus_one_values_per_point(self):
        seen = []

        def fetch(url):
            seen.append(url)
            n = len(parse_qs(urlparse(url).query)["latitude"][0].split(","))
            day = self.two_days()
            day2 = hourly("2026-12-20")["hourly"]
            for name, values in day2.items():
                day["hourly"][name] += values
            return [day] * n if n > 1 else day

        points = [(-88.0, 41.5, 0), (-87.0, 41.6, 0)]
        result = OpenMeteo(fetch).series(points, NOON, 48)
        self.assertEqual([len(r) for r in result], [49, 49])
        q = parse_qs(urlparse(seen[0]).query)
        self.assertEqual((q["start_date"][0], q["end_date"][0]), ("2026-12-18", "2026-12-20"))

    def test_each_hour_matches_its_own_forecast(self):
        response = self.two_days(wind_speed_10m={12: 11.0, 13: 22.0})
        result = OpenMeteo(lambda url: response).series([(-88.0, 41.5, 0)], NOON, 2)
        self.assertEqual([w.wind_mph for w in result[0]], [11.0, 22.0, 0.0])

    def test_many_points_are_fetched_in_batches(self):
        calls = []

        def fetch(url):
            n = len(parse_qs(urlparse(url).query)["latitude"][0].split(","))
            calls.append(n)
            return [hourly()] * n

        points = [(-88.0 + i * 0.1, 41.5, 0) for i in range(250)]
        result = OpenMeteo(fetch).series(points, NOON, 0)
        self.assertEqual(len(result), 250)
        self.assertEqual(sorted(calls), [50, 100, 100])

    def test_empty(self):
        self.assertEqual(OpenMeteo(fetch=None).series([], NOON, 48), [])


class SeriesEtaTests(SimpleTestCase):
    def test_each_point_is_read_at_the_time_the_truck_gets_there(self):
        # Wind equals the UTC hour, so we can see which hour each value came from
        response = hourly(wind_speed_10m={h: float(h) for h in range(24)})
        points = [(-88.0, 41.5, 0), (-87.0, 41.6, 2 * 3600)]  # second point is 2 hours out
        fetch = lambda url: [response, response]
        near, far = OpenMeteo(fetch).series(points, NOON, 2)
        self.assertEqual([w.wind_mph for w in near], [12.0, 13.0, 14.0])
        self.assertEqual([w.wind_mph for w in far], [14.0, 15.0, 16.0])

    def test_eta_offset_rounds_to_nearest_hour(self):
        response = hourly(wind_speed_10m={h: float(h) for h in range(24)})
        (a,) = OpenMeteo(lambda url: response).series([(-88, 41.5, 89 * 60)], NOON, 0)  # 1h29m
        (b,) = OpenMeteo(lambda url: response).series([(-88, 41.5, 90 * 60)], NOON, 0)  # 1h30m
        self.assertEqual(a[0].wind_mph, 13.0)
        self.assertEqual(b[0].wind_mph, 14.0)

    def test_date_range_covers_the_latest_arrival(self):
        seen = []

        def fetch(url):
            seen.append(url)
            data = hourly()
            for day in ("2026-12-19", "2026-12-20", "2026-12-21"):
                for name, values in hourly(day)["hourly"].items():
                    data["hourly"][name] += values
            return data

        # leaving 48h late and driving 20h more arrives on the 21st
        OpenMeteo(fetch).series([(-88, 41.5, 20 * 3600)], NOON, 48)
        q = parse_qs(urlparse(seen[0]).query)
        self.assertEqual((q["start_date"][0], q["end_date"][0]), ("2026-12-19", "2026-12-21"))


class FakeCache:
    def __init__(self):
        self.data = {}
        self.timeouts = []

    def get_many(self, keys):
        return {k: self.data[k] for k in keys if k in self.data}

    def set_many(self, mapping, timeout):
        self.data.update(mapping)
        self.timeouts.append(timeout)


class CachingTests(SimpleTestCase):
    def setUp(self):
        self.cache = FakeCache()
        self.calls = []

    def fetch(self, url):
        self.calls.append(parse_qs(urlparse(url).query)["latitude"][0])
        n = len(self.calls[-1].split(","))
        return [hourly(wind_speed_10m={12: 9.0})] * n if n > 1 else hourly(wind_speed_10m={12: 9.0})

    def meteo(self):
        return OpenMeteo(self.fetch, cache=self.cache)

    def test_repeating_a_request_does_not_hit_the_api_again(self):
        first = self.meteo().forecast([(-88.0, 41.5, NOON)])
        second = self.meteo().forecast([(-88.0, 41.5, NOON)])
        self.assertEqual(first, second)
        self.assertEqual(first[0].wind_mph, 9.0)
        self.assertEqual(len(self.calls), 1)

    def test_only_new_places_are_fetched(self):
        self.meteo().forecast([(-88.0, 41.5, NOON)])
        self.meteo().forecast([(-88.0, 41.5, NOON), (-87.0, 41.6, NOON)])
        self.assertEqual(self.calls, ["41.5", "41.6"])

    def test_cache_is_shared_between_forecast_and_series(self):
        self.meteo().forecast([(-88.0, 41.5, NOON)])
        self.meteo().series([(-88.0, 41.5, 0)], NOON.replace(hour=0), 12)
        self.assertEqual(len(self.calls), 1)

    def test_a_different_day_is_fetched(self):
        self.meteo().forecast([(-88.0, 41.5, NOON)])
        tomorrow = hourly("2026-12-19")
        self.fetch = lambda url: tomorrow
        self.meteo().forecast([(-88.0, 41.5, NOON + timedelta(days=1))])
        self.assertEqual(len(self.cache.data), 2)

    def test_entries_expire(self):
        self.meteo().forecast([(-88.0, 41.5, NOON)])
        self.assertEqual(self.cache.timeouts, [30 * 60])

    def test_incomplete_days_are_not_cached(self):
        short = hourly()
        for name in short["hourly"]:
            short["hourly"][name] = short["hourly"][name][:13]  # only through 12:00

        def fetch(url):
            self.calls.append(url)
            return short

        OpenMeteo(fetch, cache=self.cache).forecast([(-88.0, 41.5, NOON)])
        OpenMeteo(fetch, cache=self.cache).forecast([(-88.0, 41.5, NOON)])
        self.assertEqual(self.cache.data, {})
        self.assertEqual(len(self.calls), 2)


class RateLimitMessageTests(SimpleTestCase):
    def raise_http(self, code, body):
        def fetch(url):
            raise urllib.error.HTTPError(url, code, "x", {}, BytesIO(body))

        return fetch

    def message(self, fetch):
        with self.assertRaises(WeatherError) as ctx:
            OpenMeteo(fetch).forecast([(-88, 41.5, NOON)])
        return str(ctx.exception)

    def test_limit_message_is_friendly(self):
        body = b'{"error":true,"reason":"Hourly API request limit exceeded. Please try again in the next hour."}'
        for code in (429, 400):
            with self.subTest(code=code):
                message = self.message(self.raise_http(code, body))
                self.assertIn("busy", message)
                self.assertIn("try again in a few minutes", message)

    def test_429_without_a_body_is_still_friendly(self):
        self.assertIn("busy", self.message(self.raise_http(429, b"")))


class CacheSettingsTests(SimpleTestCase):
    def test_cache_can_hold_a_long_trip(self):
        # ~300 corridor places x 4 days; Django's default of 300 entries drops most of them
        from django.conf import settings

        self.assertGreaterEqual(settings.CACHES["default"]["OPTIONS"]["MAX_ENTRIES"], 3000)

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

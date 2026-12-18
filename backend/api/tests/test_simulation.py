import json
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.test import TestCase

from api.risk import RiskLevel, classify_checkpoint
from api.simulation import SimulatedWeather

START = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
# A west-to-east line, so the storm cell sits near its middle
LINE = [(-90.0 + i * 0.25, 40.0) for i in range(41)]


def level(w, load=42000):
    return classify_checkpoint(w.wind_mph, w.rain_in_hr, w.snow_in_hr, load)


class SimulatedWeatherTests(TestCase):
    def test_is_deterministic(self):
        asked = [(lng, lat, START) for lng, lat in LINE]
        self.assertEqual(SimulatedWeather().forecast(asked), SimulatedWeather().forecast(asked))

    def test_storm_reaches_high_risk_and_leaves_calm_stretches(self):
        series = SimulatedWeather().series([(lng, lat, 0) for lng, lat in LINE], START, 48)
        levels = {level(w) for hourly in series for w in hourly}
        self.assertIn(RiskLevel.LOW, levels)
        self.assertTrue(max(levels) >= RiskLevel.HIGH)

    def test_leaving_much_later_is_calmer(self):
        series = SimulatedWeather().series([(lng, lat, 0) for lng, lat in LINE], START, 48)
        worst = lambda h: max(level(hourly[h]) for hourly in series)
        self.assertTrue(worst(10) > worst(48))
        self.assertEqual(worst(48), RiskLevel.LOW)

    def test_forecast_agrees_with_series(self):
        points = [(lng, lat, i * 600) for i, (lng, lat) in enumerate(LINE)]
        series = SimulatedWeather().series(points, START, 48)
        asked = [(lng, lat, START + timedelta(seconds=off)) for lng, lat, off in points]
        forecast = SimulatedWeather().forecast(asked)
        # Checkpoints start at departure, so they line up with the slider at hour 0
        expected = [hourly[0] for hourly in series]
        self.assertEqual([round(w.wind_mph, 3) for w in forecast], [round(w.wind_mph, 3) for w in expected])

    def test_empty_input(self):
        self.assertEqual(SimulatedWeather().forecast([]), [])
        self.assertEqual(SimulatedWeather().series([], START, 48), [])

    def test_short_trip_still_gets_weather(self):
        series = SimulatedWeather().series([(-88.0, 41.6, 0), (-88.2, 41.5, 300)], START, 48)
        self.assertEqual(len(series[0]), 49)


class StormStartTests(TestCase):
    def test_a_later_departure_meets_the_same_storm_when_given_its_start(self):
        start = datetime(2026, 12, 19, 14, tzinfo=timezone.utc)
        later = start + timedelta(hours=24)
        ask = [(-90.0, 41.0, later), (-89.0, 41.0, later + timedelta(hours=2))]
        anchored = SimulatedWeather(storm_start=start).forecast(ask)
        restarted = SimulatedWeather().forecast(ask)
        # Anchored to the original departure the storm has faded by +24h
        self.assertLess(anchored[0].wind_mph, restarted[0].wind_mph)

"""Simulated storm for demos, with the same interface as `OpenMeteo`.

Real weather is often calm, which makes the risk colors, ranking and heatmap
hard to demonstrate. This builds one storm cell that sits east of the middle of
the requested area and drifts across it. Its strength peaks about 10 hours
after departure and fades by about 30 hours, so leaving later is safer.

It is deterministic and needs no network. It only depends on the requested
points, so the route checkpoints and the heatmap agree with each other.
"""

import math

from .weather import Weather

PEAK_HOUR = 10.0
SPREAD_HOURS = 9.0
DRIFT_DEG_PER_HOUR = 0.12  # the cell moves east
MIN_RADIUS_DEG = 0.15


class SimulatedWeather:
    def __init__(self, storm_start=None):
        # When the storm's clock starts. Normally that is the departure, but a later
        # departure checked against the same storm passes the original one here.
        self.storm_start = storm_start

    def forecast(self, requests):
        if not requests:
            return []
        origin = self.storm_start or min(when for _, _, when in requests)
        storm = _Storm([(lng, lat) for lng, lat, _ in requests])
        return [storm.at(lng, lat, (when - origin).total_seconds() / 3600) for lng, lat, when in requests]

    def series(self, points, start, hours):
        if not points:
            return []
        storm = _Storm([(lng, lat) for lng, lat, _ in points])
        return [
            [storm.at(lng, lat, h + offset / 3600) for h in range(hours + 1)]
            for lng, lat, offset in points
        ]


class _Storm:
    def __init__(self, places):
        lngs, lats = [p[0] for p in places], [p[1] for p in places]
        span_lng, span_lat = max(lngs) - min(lngs), max(lats) - min(lats)
        # Rounded so the checkpoints and the denser heatmap points agree on the center
        self.lng = round((min(lngs) + max(lngs)) / 2 + 0.15 * span_lng, 1)
        self.lat = round((min(lats) + max(lats)) / 2, 1)
        self.radius = max(MIN_RADIUS_DEG, 0.2 * max(span_lng, span_lat))

    def at(self, lng, lat, hours):
        strength = math.exp(-(((hours - PEAK_HOUR) / SPREAD_HOURS) ** 2))
        cx = self.lng + DRIFT_DEG_PER_HOUR * (hours - PEAK_HOUR) * self.radius / 1.5
        dx = (lng - cx) * math.cos(math.radians(lat))
        dy = lat - self.lat
        s = strength * math.exp(-((dx * dx + dy * dy) / (self.radius**2)))
        wind = 8 + 52 * s
        return Weather(
            wind_mph=wind,
            gust_mph=wind * 1.4,
            rain_in_hr=1.1 * s,
            snow_in_hr=0.0,
        )

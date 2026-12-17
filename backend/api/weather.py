"""Hourly weather from Open-Meteo (https://open-meteo.com), no API key."""

import json
import urllib.error
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import timedelta, timezone

from .routing.here import _http_get_json

URL = "https://api.open-meteo.com/v1/forecast"
HOURLY = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"
CHUNK = 100  # locations per request, keeps the URL short
MAX_WORKERS = 4
GRID = 2  # decimal places: points closer than about 1 km share a forecast


class WeatherError(Exception):
    """The forecast could not be fetched."""


@dataclass(frozen=True)
class Weather:
    wind_mph: float  # sustained wind, used for risk
    gust_mph: float  # shown to the driver, not used for risk
    rain_in_hr: float
    snow_in_hr: float


def _hour_key(when):
    """ISO hour string Open-Meteo uses, rounded to the nearest hour, in UTC."""
    when = when.astimezone(timezone.utc) + timedelta(minutes=30)
    return when.strftime("%Y-%m-%dT%H:00")


class OpenMeteo:
    def __init__(self, fetch=_http_get_json):
        self._fetch = fetch

    def forecast(self, requests):
        """Weather for each (lng, lat, datetime) in `requests`, in order.

        Datetimes must be timezone-aware. Each is matched to the nearest
        forecast hour.
        """
        if not requests:
            return []
        keys = [(round(lng, GRID), round(lat, GRID), _hour_key(when)) for lng, lat, when in requests]
        places = sorted({(lng, lat) for lng, lat, _ in keys})
        days = sorted({hour[:10] for _, _, hour in keys})

        by_place = self._collect(places, days[0], days[-1])

        return [self._at(by_place[(lng, lat)], hour) for lng, lat, hour in keys]

    def series(self, points, start, hours):
        """Weather along a trip for each possible departure, hour by hour.

        `points` are (lng, lat, eta_offset_s): a place and how long after
        departure the truck gets there. For departure `start + h hours`
        (h = 0..`hours`), each point is read at the hour the truck would
        actually be there, so a place 2 hours down the road shows the weather
        2 hours later, not the weather at departure.

        Returns one list of `hours + 1` Weather values per point, in order.
        """
        if not points:
            return []
        hour_keys = [
            [_hour_key(start + timedelta(hours=h, seconds=offset)) for h in range(hours + 1)]
            for _, _, offset in points
        ]
        days = sorted({key[:10] for keys in hour_keys for key in keys})
        keyed = [(round(lng, GRID), round(lat, GRID)) for lng, lat, _ in points]
        by_place = self._collect(sorted(set(keyed)), days[0], days[-1])
        return [
            [self._at(by_place[place], key) for key in keys]
            for place, keys in zip(keyed, hour_keys)
        ]

    def _collect(self, places, start_date, end_date):
        """Hourly data per place, fetched in parallel batches."""
        chunks = [places[i : i + CHUNK] for i in range(0, len(places), CHUNK)]
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            fetched = pool.map(lambda c: self._hourly(c, start_date, end_date), chunks)
            return {
                place: hourly
                for chunk, hourlies in zip(chunks, fetched)
                for place, hourly in zip(chunk, hourlies)
            }

    def _hourly(self, places, start_date, end_date):
        params = {
            "latitude": ",".join(str(lat) for _, lat in places),
            "longitude": ",".join(str(lng) for lng, _ in places),
            "hourly": HOURLY,
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "UTC",
            "start_date": start_date,
            "end_date": end_date,
        }
        try:
            data = self._fetch(f"{URL}?{urllib.parse.urlencode(params)}")
        except urllib.error.HTTPError as e:
            raise WeatherError(self._reason(e)) from None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            raise WeatherError("The weather service is unreachable") from None
        results = data if isinstance(data, list) else [data]
        if len(results) != len(places):
            raise WeatherError("The weather service returned an unexpected response")
        return [result["hourly"] for result in results]

    @staticmethod
    def _reason(error):
        try:
            reason = json.load(error)["reason"]
        except Exception:
            return f"Weather forecast failed (HTTP {error.code})"
        return f"Weather forecast unavailable: {reason}"

    @staticmethod
    def _at(hourly, hour):
        try:
            i = hourly["time"].index(hour)
            values = {name: hourly[name][i] for name in HOURLY.split(",")}
        except (ValueError, KeyError, IndexError):
            raise WeatherError(f"No forecast available for {hour} UTC") from None
        if any(v is None for v in values.values()):
            raise WeatherError(f"No forecast available for {hour} UTC")
        return Weather(
            wind_mph=values["wind_speed_10m"],
            gust_mph=values["wind_gusts_10m"],
            # Showers are rain too. Snowfall is already in inches of snow.
            rain_in_hr=values["rain"] + values["showers"],
            snow_in_hr=values["snowfall"],
        )

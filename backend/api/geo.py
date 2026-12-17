"""Checkpoint sampling along a route.

Pure geometry: no I/O. Coordinates are (lng, lat) pairs, the order used by
GeoJSON and most routing APIs.
"""

from bisect import bisect_right
from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_MILES = 3958.8
ALLOWED_INTERVALS_MILES = (10, 25, 50)


@dataclass(frozen=True)
class Checkpoint:
    lng: float
    lat: float
    mile: float  # distance from the origin along the route
    eta_offset_s: float  # seconds after departure
    segment_miles: float  # stretch of road this checkpoint stands for


def haversine_miles(a, b):
    lng1, lat1, lng2, lat2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * asin(sqrt(h))


def cumulative_miles(coords):
    """Distance from the start at each vertex of the path."""
    cumulative = [0.0]
    for a, b in zip(coords, coords[1:]):
        cumulative.append(cumulative[-1] + haversine_miles(a, b))
    return cumulative


def _point_at(coords, cumulative, mile):
    """Interpolate the position `mile` miles along the path."""
    if mile >= cumulative[-1]:
        return coords[-1]
    i = bisect_right(cumulative, mile) - 1
    span = cumulative[i + 1] - cumulative[i]
    t = (mile - cumulative[i]) / span if span else 0.0
    (lng1, lat1), (lng2, lat2) = coords[i], coords[i + 1]
    return (lng1 + (lng2 - lng1) * t, lat1 + (lat2 - lat1) * t)


def sample_checkpoints(coords, duration_s, interval_miles):
    """Place a checkpoint at the start, every `interval_miles`, and the end.

    ETAs assume constant speed over the route (duration spread evenly by
    distance). Each checkpoint also carries `segment_miles`: the stretch from
    the midpoint to the previous checkpoint to the midpoint to the next one.
    Segments tile the route, so they sum to its total length.
    """
    if interval_miles not in ALLOWED_INTERVALS_MILES:
        raise ValueError(f"interval_miles must be one of {ALLOWED_INTERVALS_MILES}")
    if len(coords) < 2:
        raise ValueError("a route needs at least two coordinates")
    if duration_s < 0:
        raise ValueError("duration_s must be >= 0")

    cumulative = cumulative_miles(coords)
    total = cumulative[-1]

    marks = [0.0]
    while marks[-1] + interval_miles < total:
        marks.append(marks[-1] + interval_miles)
    if total > 0:
        marks.append(total)

    checkpoints = []
    for i, mile in enumerate(marks):
        left = 0.0 if i == 0 else (marks[i - 1] + mile) / 2
        right = total if i == len(marks) - 1 else (mile + marks[i + 1]) / 2
        lng, lat = _point_at(coords, cumulative, mile)
        eta = duration_s * mile / total if total else 0.0
        checkpoints.append(Checkpoint(lng, lat, mile, eta, right - left))
    return checkpoints

"""Checkpoint sampling along a route.

Pure geometry: no I/O. Coordinates are (lng, lat) pairs, the order used by
GeoJSON and most routing APIs.
"""

from bisect import bisect_left, bisect_right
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
    start_mile: float  # the stretch of road this checkpoint stands for
    end_mile: float

    @property
    def segment_miles(self):
        return self.end_mile - self.start_mile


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


def point_at(coords, cumulative, mile):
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
        lng, lat = point_at(coords, cumulative, mile)
        eta = duration_s * mile / total if total else 0.0
        checkpoints.append(Checkpoint(lng, lat, mile, eta, left, right))
    return checkpoints


def slice_path(coords, cumulative, start, end):
    """The part of the path between two distances from the start."""
    between = coords[bisect_right(cumulative, start) : bisect_left(cumulative, end)]
    return [point_at(coords, cumulative, start), *between, point_at(coords, cumulative, end)]


def simplify(coords, tolerance_deg):
    """Drop points that barely change the shape of a line (Douglas-Peucker).

    Keeps the first and last point, and every point that sticks out more than
    `tolerance_deg` degrees from the straight line between the kept points on
    either side. Used to shrink the route lines sent to the map: a 1,000 mile
    route has tens of thousands of points, far more than a screen can show.
    Iterative, so very long routes do not hit the recursion limit.
    """
    if len(coords) <= 2 or tolerance_deg <= 0:
        return list(coords)
    # Longitude degrees get shorter away from the equator
    scale = cos(radians(sum(lat for _, lat in coords) / len(coords)))
    pts = [(lng * scale, lat) for lng, lat in coords]

    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        first, last = stack.pop()
        (x1, y1), (x2, y2) = pts[first], pts[last]
        dx, dy = x2 - x1, y2 - y1
        length = sqrt(dx * dx + dy * dy)
        far, far_distance = None, tolerance_deg
        for i in range(first + 1, last):
            x, y = pts[i]
            if length == 0:
                distance = sqrt((x - x1) ** 2 + (y - y1) ** 2)
            else:
                distance = abs(dy * (x - x1) - dx * (y - y1)) / length
            if distance > far_distance:
                far, far_distance = i, distance
        if far is not None:
            keep[far] = True
            stack.append((first, far))
            stack.append((far, last))
    return [c for c, k in zip(coords, keep) if k]

from dataclasses import dataclass


class RoutingError(Exception):
    """The routing provider failed or returned something unusable."""


@dataclass(frozen=True)
class Route:
    coords: list  # [(lng, lat), ...] in travel order
    distance_miles: float
    duration_s: float

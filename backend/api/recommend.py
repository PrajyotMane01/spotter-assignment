"""Route summaries and recommendation ranking."""

from dataclasses import dataclass

from .risk import RiskLevel


@dataclass(frozen=True)
class RouteRisk:
    duration_s: float
    distance_miles: float
    no_travel_miles: float
    severe_miles: float
    high_miles: float
    avg_risk: float  # 0 (Low) to 4 (No Travel), weighted by miles

    @property
    def rank_key(self):
        """Lower is better.

        The brief ranks by Severe miles, High miles, average risk, then travel
        time. No Travel miles come first: a route with impassable stretches
        must never beat one without, even if it has fewer Severe miles.
        """
        return (
            self.no_travel_miles,
            self.severe_miles,
            self.high_miles,
            self.avg_risk,
            self.duration_s,
        )


def summarize_route(segments, duration_s):
    """Summarize risk for one route.

    `segments` is a list of (risk_level, miles) pairs, one per checkpoint
    segment, as produced from `Checkpoint.segment_miles`.
    """
    miles_at = {level: 0.0 for level in RiskLevel}
    for level, miles in segments:
        miles_at[RiskLevel(level)] += miles
    total = sum(miles_at.values())
    avg = sum(level * miles for level, miles in miles_at.items()) / total if total else 0.0
    return RouteRisk(
        duration_s=duration_s,
        distance_miles=total,
        no_travel_miles=miles_at[RiskLevel.NO_TRAVEL],
        severe_miles=miles_at[RiskLevel.SEVERE],
        high_miles=miles_at[RiskLevel.HIGH],
        avg_risk=avg,
    )


def rank_routes(summaries):
    """Indices of `summaries`, best route first. Ties keep input order."""
    return sorted(range(len(summaries)), key=lambda i: summaries[i].rank_key)

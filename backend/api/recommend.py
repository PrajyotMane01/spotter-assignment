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
    miles_by_level: dict  # level name -> miles

    @property
    def rank_key(self):
        """Lower is better.

        The brief ranks by Severe miles, High miles, average risk, then travel
        time. No Travel miles come first: a route with impassable stretches
        must never beat one without, even if it has fewer Severe miles.
        """
        # Rounded so floating point noise cannot decide a ranking
        return (
            round(self.no_travel_miles, 1),
            round(self.severe_miles, 1),
            round(self.high_miles, 1),
            round(self.avg_risk, 2),
            round(self.duration_s / 60),  # minutes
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
        miles_by_level={level.name.lower(): miles for level, miles in miles_at.items()},
    )


def rank_routes(summaries):
    """Indices of `summaries`, best route first. Ties keep input order."""
    return sorted(range(len(summaries)), key=lambda i: summaries[i].rank_key)


def explain(best, runner_up):
    """One sentence on why `best` beat `runner_up` (the next-best route)."""
    if runner_up is None:
        return "Only one route is available."
    b, r = best.rank_key, runner_up.rank_key
    if b[0] != r[0]:
        return f"Avoids No Travel weather ({b[0]:g} vs {r[0]:g} mi)."
    if b[1] != r[1]:
        return f"Fewest Severe miles ({b[1]:g} vs {r[1]:g})."
    if b[2] != r[2]:
        return f"Fewest High-risk miles ({b[2]:g} vs {r[2]:g})."
    if b[3] != r[3]:
        return f"Lowest average risk ({b[3]:g} vs {r[3]:g})."
    if b[4] != r[4]:
        return f"Same weather risk, but {r[4] - b[4]} min faster."
    return "Equivalent to the other routes."

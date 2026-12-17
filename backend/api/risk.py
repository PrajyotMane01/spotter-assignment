"""Weather risk engine.

Classifies the weather at a single checkpoint into a risk level for a given
load weight. Pure logic: no I/O, no API calls.

Thresholds come from the assessment brief (see PLAN.md for the sources used to
sanity-check them).

Boundary convention: ranges in the brief share edge values (e.g. rain
"0.10-0.25" and "0.25-0.50"). A shared edge goes to the HIGHER level, the
conservative choice for a safety tool. The one exception is where the brief
is explicit: No Travel for rain and snow is strictly ">" its limit, so
exactly 1.00 in/hr rain and exactly 3.0 in/hr snow stay Severe.
"""

from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self):
        return self.name.replace("_", " ").title()


# (lower bound, level). A value gets the level of the highest lower bound it
# reaches (inclusive), so a shared edge goes to the higher level.
WIND_MPH = (
    (0, RiskLevel.LOW),
    (25, RiskLevel.MODERATE),
    (35, RiskLevel.HIGH),
    (45, RiskLevel.SEVERE),
    (55, RiskLevel.NO_TRAVEL),  # >= 55 mph
)

# No Travel is strictly greater than the limit, so the limit itself is Severe.
RAIN_IN_HR = (
    (0, RiskLevel.LOW),
    (0.10, RiskLevel.MODERATE),
    (0.25, RiskLevel.HIGH),
    (0.50, RiskLevel.SEVERE),
)
RAIN_NO_TRAVEL_ABOVE = 1.00

SNOW_IN_HR = (
    (0, RiskLevel.LOW),
    (0.5, RiskLevel.MODERATE),
    (1.0, RiskLevel.HIGH),
    (2.0, RiskLevel.SEVERE),
)
SNOW_NO_TRAVEL_ABOVE = 3.0

# Load rules (pounds). Both are strictly "over" the limit.
HEAVY_LOAD_LB = 30_000  # wind 45-54 mph and load over this -> No Travel
VERY_HEAVY_LOAD_LB = 40_000  # wind 35-44 mph and load over this -> Severe


def _lookup(table, value):
    level = table[0][1]
    for lower_bound, table_level in table:
        if value >= lower_bound:
            level = table_level
    return level


def _check_non_negative(**values):
    for name, value in values.items():
        if value < 0:
            raise ValueError(f"{name} must be >= 0, got {value}")


def classify_wind(wind_mph, load_lb):
    """Wind risk, including the load-based overrides."""
    _check_non_negative(wind_mph=wind_mph, load_lb=load_lb)
    level = _lookup(WIND_MPH, wind_mph)
    if 45 <= wind_mph < 55 and load_lb > HEAVY_LOAD_LB:
        level = max(level, RiskLevel.NO_TRAVEL)
    elif 35 <= wind_mph < 45 and load_lb > VERY_HEAVY_LOAD_LB:
        level = max(level, RiskLevel.SEVERE)
    return level


def classify_rain(rain_in_hr):
    _check_non_negative(rain_in_hr=rain_in_hr)
    if rain_in_hr > RAIN_NO_TRAVEL_ABOVE:
        return RiskLevel.NO_TRAVEL
    return _lookup(RAIN_IN_HR, rain_in_hr)


def classify_snow(snow_in_hr):
    _check_non_negative(snow_in_hr=snow_in_hr)
    if snow_in_hr > SNOW_NO_TRAVEL_ABOVE:
        return RiskLevel.NO_TRAVEL
    return _lookup(SNOW_IN_HR, snow_in_hr)


def classify_checkpoint(wind_mph, rain_in_hr, snow_in_hr, load_lb):
    """Overall risk at a checkpoint: the worst of wind, rain and snow."""
    return max(
        classify_wind(wind_mph, load_lb),
        classify_rain(rain_in_hr),
        classify_snow(snow_in_hr),
    )

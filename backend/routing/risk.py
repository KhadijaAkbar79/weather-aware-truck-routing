"""Weather risk rules from the assessment brief.

Levels are ordered, so the worst of wind / rain / snow wins at a checkpoint.
"""
from dataclasses import dataclass

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = range(5)
LEVEL_NAMES = ["Low", "Moderate", "High", "Severe", "No Travel"]

# Lower bounds for Moderate, High, Severe, No Travel.
# Wind: <25 | 25-34 | 35-44 | 45-54 | >=55 mph
WIND_MPH = (25, 35, 45, 55)
# Rain: <0.10 | 0.10-0.25 | 0.25-0.50 | 0.50-1.00 | >1.00 in/hr
RAIN_IN_HR = (0.10, 0.25, 0.50, 1.00)
# Snow: <0.5 | 0.5-1.0 | 1.0-2.0 | 2.0-3.0 | >3.0 in/hr
SNOW_IN_HR = (0.5, 1.0, 2.0, 3.0)


def _wind_level(mph: float) -> int:
    for level, bound in enumerate(WIND_MPH):
        if mph < bound:
            return level
    return NO_TRAVEL


def _precip_level(value: float, bounds: tuple) -> int:
    # The brief puts the exact upper value inside the band ("0.50-1.00" is
    # Severe), and only strictly greater than the last bound is No Travel.
    moderate, high, severe, no_travel = bounds
    if value < moderate:
        return LOW
    if value < high:
        return MODERATE
    if value < severe:
        return HIGH
    if value <= no_travel:
        return SEVERE
    return NO_TRAVEL


@dataclass
class Risk:
    level: int
    reasons: list

    @property
    def name(self) -> str:
        return LEVEL_NAMES[self.level]


def classify(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> Risk:
    wind = _wind_level(wind_mph)
    rain = _precip_level(rain_in_hr, RAIN_IN_HR)
    snow = _precip_level(snow_in_hr, SNOW_IN_HR)
    level = max(wind, rain, snow)
    reasons = []
    if wind == level and wind > LOW:
        reasons.append(f"wind {wind_mph:.0f} mph")
    if rain == level and rain > LOW:
        reasons.append(f"rain {rain_in_hr:.2f} in/hr")
    if snow == level and snow > LOW:
        reasons.append(f"snow {snow_in_hr:.2f} in/hr")

    # Load rules: heavy trucks are more exposed to strong crosswinds.
    if wind_mph >= 55:
        level = NO_TRAVEL  # any load
    elif 45 <= wind_mph < 55 and load_lb > 30_000:
        if level < NO_TRAVEL:
            reasons.append(f"wind {wind_mph:.0f} mph with load over 30,000 lb")
        level = NO_TRAVEL
    elif 35 <= wind_mph < 45 and load_lb > 40_000:
        if level < SEVERE:
            reasons.append(f"wind {wind_mph:.0f} mph with load over 40,000 lb")
            level = SEVERE

    return Risk(level, reasons)

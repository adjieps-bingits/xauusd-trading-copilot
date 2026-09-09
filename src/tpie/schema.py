"""Canonical column schema for the research dataset.

Every row = one XAUUSD M15 bar + engineered features + labels.
Store continuous angles; binary aspect flags are optional derived columns.
"""

from __future__ import annotations

from dataclasses import dataclass, field


RAW_OHLCV = [
    "datetime",
    "open",
    "high",
    "low",
    "close",
    "volume",
]

TECHNICAL = [
    "atr",
    "atr_pctile",
    "rsi",
    "ema_20",
    "ema_50",
    "ema_200",
    "adx",
    "macd",
    "macd_signal",
    "macd_hist",
    "roc",
    "trend_bull_20_50",
    "trend_bull_50_200",
    "dist_to_swing_high_atr",
    "dist_to_swing_low_atr",
]

FIBONACCI = [
    "fib_236",
    "fib_382",
    "fib_500",
    "fib_618",
    "fib_786",
    "dist_fib_236_atr",
    "dist_fib_382_atr",
    "dist_fib_500_atr",
    "dist_fib_618_atr",
    "dist_fib_786_atr",
    "swing_high",
    "swing_low",
]

TIME = [
    "hour",
    "day_of_week",
    "day_of_month",
    "day_of_year",
    "month",
    "session_asia",
    "session_london",
    "session_newyork",
    "session_overlap",
]

CYCLE = [
    "ret_lag_4",
    "ret_lag_8",
    "ret_lag_16",
    "ret_lag_24",
    "ret_lag_48",
    "ret_lag_96",
    "vol_lag_16",
    "vol_lag_96",
]

GANN = [
    "price_mod_45",
    "dist_gann_level_atr",
    "bars_from_cycle_16",
    "bars_from_cycle_48",
    "bars_from_cycle_96",
    "bars_from_cycle_192",
]

ASTRO_PLANETS = [
    "sun_deg",
    "moon_deg",
    "mercury_deg",
    "venus_deg",
    "mars_deg",
    "jupiter_deg",
    "saturn_deg",
    "uranus_deg",
    "neptune_deg",
    "pluto_deg",
    "mercury_retrograde",
]

# Angle columns are generated for each configured pair, e.g. mars_jupiter_angle
ASTRO_ASPECT_SUFFIXES = [
    "_angle",
    "_dist_0",
    "_dist_60",
    "_dist_90",
    "_dist_120",
    "_dist_180",
]

LABELS = [
    "approach_dir",       # +1 up, -1 down, 0 flat
    "fwd_max_up_atr",     # max upside excursion / ATR over horizon
    "fwd_max_down_atr",   # max downside excursion / ATR over horizon
    "y_rev_up",           # 1 if meaningful upside move within horizon
    "y_rev_down",         # 1 if meaningful downside move within horizon
    "y_reversal",         # 1 if opposing move vs approach hits threshold
    "y_reversal_dir",     # +1 reverse-up, -1 reverse-down, 0 none
]


FEATURE_FAMILIES: dict[str, list[str]] = {
    "technical": TECHNICAL + TIME,  # calendar/session treated as baseline context
    "fibonacci": FIBONACCI,
    "cycle": CYCLE,
    "gann": GANN,
    "astrology": ASTRO_PLANETS,  # + dynamic pair columns at runtime
}


@dataclass
class DatasetSchema:
    raw: list[str] = field(default_factory=lambda: list(RAW_OHLCV))
    technical: list[str] = field(default_factory=lambda: list(TECHNICAL))
    fibonacci: list[str] = field(default_factory=lambda: list(FIBONACCI))
    time: list[str] = field(default_factory=lambda: list(TIME))
    cycle: list[str] = field(default_factory=lambda: list(CYCLE))
    gann: list[str] = field(default_factory=lambda: list(GANN))
    astro_planets: list[str] = field(default_factory=lambda: list(ASTRO_PLANETS))
    labels: list[str] = field(default_factory=lambda: list(LABELS))

    def all_static_columns(self) -> list[str]:
        return (
            self.raw
            + self.technical
            + self.fibonacci
            + self.time
            + self.cycle
            + self.gann
            + self.astro_planets
            + self.labels
        )

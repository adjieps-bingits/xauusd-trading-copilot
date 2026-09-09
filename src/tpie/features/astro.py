"""Planetary longitude + aspect geometry features.

Hypothesis only: continuous angles may contain incremental timing information.
We store degrees and distances-to-aspect — not astrological verdicts.

Backends (first available wins):
  1) swisseph via pysweph (fast C ext; needs matching Python wheel / MSVC)
  2) skyfield + de421.bsp (pure Python wheels; works on newer Python)
"""

from __future__ import annotations

from datetime import timezone
from pathlib import Path

import numpy as np
import pandas as pd

from tpie.logging_util import log
from tpie.utils import angular_distance, distance_to_aspect

_EPHEMERIS_DIR = Path(__file__).resolve().parents[3] / "data" / "ephemeris"

PLANET_MAP = {
    "sun": "SUN",
    "moon": "MOON",
    "mercury": "MERCURY",
    "venus": "VENUS",
    "mars": "MARS",
    "jupiter": "JUPITER",
    "saturn": "SATURN",
    "uranus": "URANUS",
    "neptune": "NEPTUNE",
    "pluto": "PLUTO",
}

SKYFIELD_BODIES = {
    "sun": "sun",
    "moon": "moon",
    "mercury": "mercury",
    "venus": "venus",
    "mars": "mars",
    "jupiter": "jupiter barycenter",
    "saturn": "saturn barycenter",
    "uranus": "uranus barycenter",
    "neptune": "neptune barycenter",
    "pluto": "pluto barycenter",
}


def _load_swe():
    try:
        import swisseph as swe  # pysweph / pyswisseph

        return swe
    except ImportError:
        return None


def _longitude_at(swe, jd_ut: float, body_id: int) -> tuple[float, float]:
    """Return (ecliptic_longitude_deg, longitude_speed)."""
    flags = swe.FLG_SWIEPH | swe.FLG_SPEED
    result = swe.calc_ut(jd_ut, body_id, flags)
    coords = result[0]
    return float(coords[0]), float(coords[3])


def _compute_planet_frame_swe(datetimes: pd.Series, planets: list[str], swe) -> pd.DataFrame:
    body_ids = [(p, getattr(swe, PLANET_MAP[p])) for p in planets]
    ts = pd.to_datetime(datetimes, utc=True)
    n = len(ts)
    data: dict[str, np.ndarray] = {f"{p}_deg": np.empty(n, dtype=float) for p in planets}
    if "mercury" in planets:
        data["mercury_retrograde"] = np.empty(n, dtype=np.int8)

    log(f"astro backend=swisseph bars={n} bodies={len(planets)}")
    report_every = max(1, n // 20)
    for i, t in enumerate(ts):
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        ut = t.astimezone(timezone.utc)
        jd = swe.julday(
            ut.year,
            ut.month,
            ut.day,
            ut.hour + ut.minute / 60.0 + ut.second / 3600.0,
        )
        for name, bid in body_ids:
            lon, speed = _longitude_at(swe, jd, bid)
            data[f"{name}_deg"][i] = lon
            if name == "mercury":
                data["mercury_retrograde"][i] = 1 if speed < 0 else 0
        if (i + 1) % report_every == 0 or i + 1 == n:
            log(f"astro progress {i + 1}/{n} ({100.0 * (i + 1) / n:.0f}%)")
    return pd.DataFrame(data, index=datetimes.index)


def _compute_planet_frame_skyfield(datetimes: pd.Series, planets: list[str]) -> pd.DataFrame:
    from skyfield.api import load
    from skyfield.framelib import ecliptic_frame

    cache = _EPHEMERIS_DIR
    cache.mkdir(parents=True, exist_ok=True)
    load.directory = str(cache)

    ts = load.timescale()
    eph = load("de421.bsp")
    earth = eph["earth"]

    ut = pd.to_datetime(datetimes, utc=True)
    t = ts.utc(
        ut.dt.year.to_numpy(),
        ut.dt.month.to_numpy(),
        ut.dt.day.to_numpy(),
        ut.dt.hour.to_numpy(),
        ut.dt.minute.to_numpy(),
        (ut.dt.second + ut.dt.microsecond / 1e6).to_numpy(),
    )
    log(f"astro backend=skyfield bars={len(ut)} bodies={len(planets)} eph={cache / 'de421.bsp'}")

    data: dict[str, np.ndarray] = {}
    for name in planets:
        body_key = SKYFIELD_BODIES[name]
        _lat, lon, _dist = earth.at(t).observe(eph[body_key]).apparent().frame_latlon(ecliptic_frame)
        deg = np.asarray(lon.degrees, dtype=float)
        data[f"{name}_deg"] = deg
        if name == "mercury":
            # sign of unwrapped longitude gradient ~ retrograde when negative
            unwrapped = np.unwrap(np.deg2rad(deg))
            speed = np.gradient(unwrapped)
            data["mercury_retrograde"] = (speed < 0).astype(np.int8)
        log(f"astro planet done: {name}")
    return pd.DataFrame(data, index=datetimes.index)


def compute_planet_frame(datetimes: pd.Series, planets: list[str]) -> pd.DataFrame:
    """Vector of ecliptic longitudes for each timestamp (UTC)."""
    swe = _load_swe()
    if swe is not None:
        return _compute_planet_frame_swe(datetimes, planets, swe)
    try:
        import skyfield  # noqa: F401
    except ImportError as exc:
        raise ImportError(
            "No planetary backend. In env xauusd (Python 3.14) use:\n"
            "  pip install skyfield\n"
            "Or use Python 3.11–3.13 and: pip install pysweph"
        ) from exc
    return _compute_planet_frame_skyfield(datetimes, planets)


def add_aspect_features(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    pairs = cfg["astro"]["pairs"]
    aspects = cfg["astro"]["classic_aspects"]
    out = df.copy()
    for a, b in pairs:
        col_a, col_b = f"{a}_deg", f"{b}_deg"
        angle = angular_distance(out[col_a].to_numpy(), out[col_b].to_numpy())
        key = f"{a}_{b}"
        out[f"{key}_angle"] = angle
        for asp in aspects:
            out[f"{key}_dist_{int(asp)}"] = distance_to_aspect(angle, float(asp))
    return out


def add_orb_flags(df: pd.DataFrame, pair: str, aspect: int, orb: float) -> pd.Series:
    """Binary flag: angle within orb of classic aspect."""
    dist_col = f"{pair}_dist_{aspect}"
    return (df[dist_col] <= orb).astype(int)


def add_astro_features(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    planets = cfg["astro"]["planets"]
    planet_df = compute_planet_frame(df["datetime"], planets)
    out = pd.concat([df.reset_index(drop=True), planet_df.reset_index(drop=True)], axis=1)
    return add_aspect_features(out, cfg)


def has_astro_columns(df: pd.DataFrame) -> bool:
    return any(str(c).endswith("_deg") for c in df.columns)


def shuffle_astro_block(df: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    """Null test: permute astro columns across time while keeping price intact."""
    out = df.copy()
    astro_cols = [c for c in out.columns if c.endswith("_deg") or "_angle" in c or "_dist_" in c]
    astro_cols += [c for c in out.columns if c == "mercury_retrograde"]
    astro_cols = sorted(set(astro_cols))
    rng = np.random.default_rng(seed)
    perm = rng.permutation(len(out))
    out[astro_cols] = out[astro_cols].to_numpy()[perm]
    return out

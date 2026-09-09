"""Feature family orchestration."""

from tpie.features.astro import add_astro_features, shuffle_astro_block
from tpie.features.cycle import add_cycle_features
from tpie.features.fibonacci import add_fibonacci_features
from tpie.features.gann import add_gann_features
from tpie.features.price import add_technical_features
from tpie.features.time_features import add_time_features

__all__ = [
    "add_technical_features",
    "add_fibonacci_features",
    "add_time_features",
    "add_cycle_features",
    "add_gann_features",
    "add_astro_features",
    "shuffle_astro_block",
    "build_feature_matrix",
]


def build_feature_matrix(df, cfg, families=None):
    """Build selected feature families in a leak-safe order (past-only ops)."""
    families = families or ["technical", "fibonacci", "cycle", "gann", "astrology"]
    out = df.copy()
    # Technical includes ATR needed by other families
    if "technical" in families or any(f in families for f in ("fibonacci", "gann", "cycle")):
        out = add_technical_features(out, cfg)
        out = add_time_features(out, cfg)
    if "fibonacci" in families:
        out = add_fibonacci_features(out, cfg)
    if "cycle" in families:
        out = add_cycle_features(out, cfg)
    if "gann" in families:
        out = add_gann_features(out, cfg)
    if "astrology" in families:
        out = add_astro_features(out, cfg)
    return out

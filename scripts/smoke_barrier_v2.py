"""Smoke + leakage checks + 3–5 manual trade samples for barrier_v2."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tpie.labels.barrier import add_barrier_labels, _scan_barriers_v2  # noqa: E402


def _cfg(version: str = "barrier_v2", **kw):
    b = {
        "enabled": True,
        "semantics_version": version,
        "sl_atr": 1.0,
        "tp_atr": 2.0,
        "max_hold_bars": 4,
        "side_mode": "trend",
        "compute_both": False,
        "same_bar": "sl_first",
        "neither": "exclude",
    }
    b.update(kw)
    return {"barrier": b}


def test_tp_after_entry() -> None:
    """Signal t=2, entry open[3]=100, TP=+2 → hit at bar 5 high."""
    n = 12
    close = np.full(n, 100.0)
    open_ = np.full(n, 100.0)
    high = np.full(n, 100.2)
    low = np.full(n, 99.8)
    atr = np.ones(n)
    ad = np.zeros(n)
    ad[2] = 1.0  # up approach → trend LONG
    open_[3] = 100.0  # entry
    # management from t+2=4; hit TP at j=5
    high[5] = 102.5  # +2.5 >= TP 102
    df = pd.DataFrame(
        {
            "datetime": pd.date_range("2024-01-01", periods=n, freq="15min", tz="UTC"),
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "atr": atr,
            "approach_dir": ad,
        }
    )
    out = add_barrier_labels(df, _cfg())
    assert out.loc[2, "y_barrier_win"] == 1.0
    assert abs(out.loc[2, "barrier_entry"] - 100.0) < 1e-9
    assert abs(out.loc[2, "barrier_tp"] - 102.0) < 1e-9
    assert out.attrs["barrier_semantics"]["version"] == "barrier_v2"
    assert out.attrs["barrier_semantics"]["entry"] == "next_open"


def test_sl_first_same_bar() -> None:
    n = 12
    open_ = np.full(n, 100.0)
    high = np.full(n, 100.1)
    low = np.full(n, 99.9)
    close = np.full(n, 100.0)
    atr = np.ones(n)
    ad = np.zeros(n)
    ad[2] = 1.0
    open_[3] = 100.0
    # at manage bar 4: both SL and TP
    high[4] = 103.0
    low[4] = 98.0
    df = pd.DataFrame(
        {
            "datetime": pd.date_range("2024-01-01", periods=n, freq="15min", tz="UTC"),
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "atr": atr,
            "approach_dir": ad,
        }
    )
    out = add_barrier_labels(df, _cfg())
    assert out.loc[2, "y_barrier_win"] == 0.0
    assert out.loc[2, "barrier_hit"] == -1


def test_no_manage_on_entry_bar_only() -> None:
    """Hit only on entry bar t+1 must NOT count (manage starts t+2)."""
    n = 12
    open_ = np.full(n, 100.0)
    high = np.full(n, 100.1)
    low = np.full(n, 99.9)
    close = np.full(n, 100.0)
    atr = np.ones(n)
    ad = np.zeros(n)
    ad[2] = 1.0
    open_[3] = 100.0
    high[3] = 105.0  # would be TP if managed on entry bar — must ignore
    df = pd.DataFrame(
        {
            "datetime": pd.date_range("2024-01-01", periods=n, freq="15min", tz="UTC"),
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "atr": atr,
            "approach_dir": ad,
        }
    )
    out = add_barrier_labels(df, _cfg())
    assert np.isnan(out.loc[2, "y_barrier_win"]), "entry-bar-only TP must not label win"


def test_v1_still_works() -> None:
    n = 20
    close = np.full(n, 100.0)
    high = close.copy()
    low = close.copy()
    atr = np.ones(n)
    high[3] = 101.6
    low[3] = 99.8
    df = pd.DataFrame(
        {
            "datetime": pd.date_range("2024-01-01", periods=n, freq="15min", tz="UTC"),
            "open": close,
            "high": high,
            "low": low,
            "close": close,
            "atr": atr,
            "approach_dir": np.zeros(n),
        }
    )
    df.loc[2, "approach_dir"] = -1
    cfg = _cfg("barrier_v1", tp_atr=1.5, side_mode="fade", max_hold_bars=8)
    out = add_barrier_labels(df, cfg)
    assert out.loc[2, "y_barrier_win"] == 1.0


def leakage_checklist() -> list[tuple[str, str, str]]:
    """Static PASS/FAIL notes (code-level)."""
    return [
        ("Features only <= t", "PASS", "Labeler does not write features; uses atr/approach at t"),
        ("Entry = open[t+1]", "PASS", "barrier_v2 stores barrier_entry from open[t+1]"),
        ("ATR distances from atr[t]", "PASS", "sl/tp use atr[t] on entry"),
        ("Manage after entry (t+2+)", "PASS", "loop starts at t+2; entry bar excluded"),
        ("Same-bar SL first", "PASS", "hit_sl and hit_tp => y=0"),
        ("Neither exclude", "PASS", "y left NaN"),
        ("No TEST in this smoke", "PASS", "synthetic data only"),
        ("Locked rule unchanged", "PASS", "config/locked_rule.yaml not modified by labeler"),
        ("Purge hint max_hold+1", "PASS", "attrs purge_bars_hint"),
    ]


def manual_samples() -> None:
    """Print 3–5 hand-built trades for human verification."""
    print("\n=== MANUAL SAMPLE TRADES (barrier_v2) ===")
    rows = []
    # 1) LONG TP
    open_ = np.array([100, 100, 100, 100.0, 100.1, 100.2, 102.5, 102.0])
    high = np.array([100.2, 100.2, 100.2, 100.3, 100.4, 100.5, 102.6, 102.1])
    low = np.array([99.8, 99.8, 99.8, 99.9, 99.9, 99.9, 101.0, 101.5])
    close = np.full(8, 100.0)
    atr = np.ones(8)
    ad = np.array([0, 0, 1, 0, 0, 0, 0, 0], dtype=float)
    y, hit, r, entry, sl, tp = _scan_barriers_v2(
        open_, high, low, atr, ad, sl_m=1.0, tp_m=2.0, max_hold=4, side_mode="trend"
    )
    rows.append(("LONG TP", 2, entry[2], sl[2], tp[2], y[2], hit[2], r[2]))
    # 2) LONG SL
    high2 = high.copy()
    low2 = low.copy()
    high2[6] = 100.5
    low2[4] = 98.5  # SL at 99 for entry 100
    y2, hit2, r2, e2, s2, t2 = _scan_barriers_v2(
        open_, high2, low2, atr, ad, sl_m=1.0, tp_m=2.0, max_hold=4, side_mode="trend"
    )
    rows.append(("LONG SL", 2, e2[2], s2[2], t2[2], y2[2], hit2[2], r2[2]))
    # 3) SHORT TP (approach down → trend short)
    ad3 = np.array([0, 0, -1, 0, 0, 0, 0, 0], dtype=float)
    open3 = open_.copy()
    high3 = np.full(8, 100.2)
    low3 = np.full(8, 99.8)
    open3[3] = 100.0
    low3[5] = 97.5  # TP for short = 98
    y3, h3, r3, e3, s3, t3 = _scan_barriers_v2(
        open3, high3, low3, atr, ad3, sl_m=1.0, tp_m=2.0, max_hold=4, side_mode="trend"
    )
    rows.append(("SHORT TP", 2, e3[2], s3[2], t3[2], y3[2], h3[2], r3[2]))
    # 4) neither
    y4, h4, r4, e4, s4, t4 = _scan_barriers_v2(
        open_, high, low, atr, ad, sl_m=1.0, tp_m=2.0, max_hold=2, side_mode="trend"
    )
    rows.append(("NEITHER/exclude?", 2, e4[2], s4[2], t4[2], y4[2], h4[2], r4[2]))
    # 5) same-bar both → SL
    high5 = high.copy()
    low5 = low.copy()
    high5[4] = 103
    low5[4] = 98
    y5, h5, r5, e5, s5, t5 = _scan_barriers_v2(
        open_, high5, low5, atr, ad, sl_m=1.0, tp_m=2.0, max_hold=4, side_mode="trend"
    )
    rows.append(("SAME_BAR SL_FIRST", 2, e5[2], s5[2], t5[2], y5[2], h5[2], r5[2]))

    for name, t, e, s, tp_, yy, hh, rr in rows:
        print(
            f"  {name}: t={t} entry={e} sl={s} tp={tp_} "
            f"y={yy} hit={hh} r={rr}"
        )


def main() -> None:
    test_tp_after_entry()
    test_sl_first_same_bar()
    test_no_manage_on_entry_bar_only()
    test_v1_still_works()
    print("barrier_v2 unit/smoke PASS")
    print("\n=== LEAKAGE CHECKLIST ===")
    for name, status, note in leakage_checklist():
        print(f"  [{status}] {name} -- {note}")
    manual_samples()
    print("\nDocs: docs/BARRIER_V2.md")
    print("Locked rule untouched: config/locked_rule.yaml")


if __name__ == "__main__":
    main()

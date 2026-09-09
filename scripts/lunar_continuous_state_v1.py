"""LUNAR_CONTINUOUS_STATE_v1 (H4) — locked cycle → market-state discovery.

docs/HYPOTHESIS_LUNAR_CONTINUOUS_STATE_v1.md
8×45° bins; vol / persistence H=16 / vol-transition; placebo φ+90°.
No strategy, no bin picking, no Asia confluence.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import numpy as np
import pandas as pd
from scipy import stats

from tpie.experiment_log import finalize_run, start_run, write_metrics
from tpie.logging_util import log_block
from tpie.pipeline import DEFAULT_GOLD, write_frame
from tpie.utils import load_config

DISCOVERY_END = pd.Timestamp("2025-12-31 23:59:59", tz="UTC")
HOLDOUT_START = pd.Timestamp("2026-01-01 00:00:00", tz="UTC")
SEED = 42
N_BOOT = 2000
HORIZON = 16
ALPHA = 0.01
HYP_PATH = ROOT / "docs" / "HYPOTHESIS_LUNAR_CONTINUOUS_STATE_v1.md"


def _phi_bin(phi: np.ndarray) -> np.ndarray:
    phi = np.asarray(phi, dtype=float) % 360.0
    return np.floor(phi / 45.0).astype(int) % 8


def _boot_range(rates: list[float], ns: list[int], seed: int) -> dict:
    """Bootstrap max(p)-min(p) across bins with binomial resampling."""
    rng = np.random.default_rng(seed)
    rates_a = np.asarray(rates, float)
    ns_a = np.asarray(ns, int)
    if np.any(~np.isfinite(rates_a)) or np.any(ns_a <= 0):
        return {"range": None, "ci_low": None, "ci_high": None, "ci_excludes_0": False}
    obs = float(np.nanmax(rates_a) - np.nanmin(rates_a))
    boots = np.empty(N_BOOT)
    for i in range(N_BOOT):
        ps = []
        for p, n in zip(rates_a, ns_a):
            k = rng.binomial(n, float(np.clip(p, 0, 1)))
            ps.append(k / n)
        boots[i] = max(ps) - min(ps)
    lo, hi = float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975))
    return {
        "range": obs,
        "ci_low": lo,
        "ci_high": hi,
        # range is always ≥0; "excludes 0" ≈ lower CI > small epsilon
        "ci_excludes_0": bool(lo > 1e-6),
    }


def _prep_bars(df: pd.DataFrame) -> pd.DataFrame:
    need = ["datetime", "open", "high", "low", "close", "atr", "sun_deg", "moon_deg"]
    for c in need:
        if c not in df.columns:
            raise SystemExit(f"Missing {c}")
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    out["phi"] = (out["moon_deg"].to_numpy(float) - out["sun_deg"].to_numpy(float)) % 360.0
    out["phi_placebo"] = (out["phi"] + 90.0) % 360.0
    out["bin"] = _phi_bin(out["phi"])
    out["bin_placebo"] = _phi_bin(out["phi_placebo"])
    atr = out["atr"].to_numpy(float)
    close = out["close"].to_numpy(float)
    high = out["high"].to_numpy(float)
    low = out["low"].to_numpy(float)
    out["hl_atr"] = (high - low) / np.where(atr > 0, atr, np.nan)
    prev = np.roll(close, 1)
    prev[0] = np.nan
    out["abs_ret_atr"] = np.abs(close - prev) / np.where(atr > 0, atr, np.nan)

    if "approach_dir" in out.columns:
        ad = out["approach_dir"].to_numpy(float)
    else:
        ad = np.zeros(len(out))
    persist = np.full(len(out), np.nan)
    for i in range(len(out) - HORIZON):
        if ad[i] == 0 or not np.isfinite(ad[i]):
            continue
        nxt = close[i + HORIZON] - close[i]
        if not np.isfinite(nxt):
            continue
        persist[i] = 1.0 if np.sign(nxt) == np.sign(ad[i]) else 0.0
    out["persist"] = persist
    out["date"] = out["datetime"].dt.floor("D")
    out["year"] = out["datetime"].dt.year
    return out


def _vol_kw(part: pd.DataFrame, bin_col: str) -> dict:
    samples = [part.loc[part[bin_col] == b, "hl_atr"].dropna().to_numpy() for b in range(8)]
    samples = [s for s in samples if len(s) > 0]
    if len(samples) < 2:
        return {"H": None, "p": None, "significant_alpha_0_01": False}
    H, p = stats.kruskal(*samples)
    return {"H": float(H), "p": float(p), "significant_alpha_0_01": bool(p < ALPHA)}


def _bin_means(part: pd.DataFrame, bin_col: str, value_col: str) -> pd.DataFrame:
    rows = []
    for b in range(8):
        s = part.loc[part[bin_col] == b, value_col]
        rows.append(
            {
                "bin": b,
                "phi_lo": b * 45,
                "phi_hi": (b + 1) * 45,
                "n": int(s.notna().sum()),
                "mean": float(s.mean()) if s.notna().any() else None,
            }
        )
    return pd.DataFrame(rows)


def _persist_by_bin(part: pd.DataFrame, bin_col: str, seed: int) -> tuple[pd.DataFrame, dict]:
    rows = []
    rates, ns = [], []
    for b in range(8):
        s = part.loc[part[bin_col] == b, "persist"].dropna()
        n = int(len(s))
        p = float(s.mean()) if n else None
        rows.append({"bin": b, "n": n, "p_persist": p})
        if n and p is not None:
            rates.append(p)
            ns.append(n)
    boot = _boot_range(rates, ns, seed)
    # chi-square contingency
    table = []
    for b in range(8):
        s = part.loc[part[bin_col] == b, "persist"].dropna()
        if len(s) == 0:
            continue
        table.append([int((s == 1).sum()), int((s == 0).sum())])
    if len(table) >= 2:
        chi2, p, dof, _ = stats.chi2_contingency(table)
        chi = {"chi2": float(chi2), "p": float(p), "dof": int(dof), "significant_alpha_0_01": bool(p < ALPHA)}
    else:
        chi = {"chi2": None, "p": None, "significant_alpha_0_01": False}
    return pd.DataFrame(rows), {**boot, "chi2": chi}


def _day_transition(bars: pd.DataFrame, bin_col: str, disc_mask: pd.Series) -> tuple[pd.DataFrame, float]:
    day = (
        bars.groupby("date", as_index=False)
        .agg(
            vol_day=("hl_atr", "mean"),
            year=("year", "first"),
            bin_day=(bin_col, lambda s: int(s.mode().iloc[0]) if len(s) else -1),
            phi_mean=("phi" if bin_col == "bin" else "phi_placebo", "mean"),
        )
        .sort_values("date")
        .reset_index(drop=True)
    )
    # recompute bin from mean phi for consistency with hyp day assignment
    phi_col = "phi" if bin_col == "bin" else "phi_placebo"
    # merge phi mean from bars
    phi_day = bars.groupby("date")[phi_col].mean()
    day["phi_mean"] = day["date"].map(phi_day)
    day["bin_day"] = _phi_bin(day["phi_mean"].to_numpy())
    day["vol_prev"] = day["vol_day"].shift(1)
    day["dvol"] = (day["vol_day"] - day["vol_prev"]).abs()
    disc_dates = set(bars.loc[disc_mask, "date"])
    disc_dvol = day.loc[day["date"].isin(disc_dates), "dvol"].dropna()
    thr = float(disc_dvol.quantile(0.75)) if len(disc_dvol) else np.nan
    day["transition"] = (day["dvol"] >= thr).astype(float)
    day.loc[day["dvol"].isna(), "transition"] = np.nan
    return day, thr


def _transition_by_bin(day: pd.DataFrame, seed: int) -> tuple[pd.DataFrame, dict]:
    rows, rates, ns = [], [], []
    for b in range(8):
        s = day.loc[day["bin_day"] == b, "transition"].dropna()
        n = int(len(s))
        p = float(s.mean()) if n else None
        rows.append({"bin": b, "n": n, "p_transition": p})
        if n and p is not None:
            rates.append(p)
            ns.append(n)
    boot = _boot_range(rates, ns, seed)
    table = []
    for b in range(8):
        s = day.loc[day["bin_day"] == b, "transition"].dropna()
        if len(s) == 0:
            continue
        table.append([int((s == 1).sum()), int((s == 0).sum())])
    if len(table) >= 2:
        chi2, p, dof, _ = stats.chi2_contingency(table)
        chi = {"chi2": float(chi2), "p": float(p), "dof": int(dof), "significant_alpha_0_01": bool(p < ALPHA)}
    else:
        chi = {"chi2": None, "p": None, "significant_alpha_0_01": False}
    return pd.DataFrame(rows), {**boot, "chi2": chi}


def _analyze(bars: pd.DataFrame, bin_col: str, tag: str, disc_mask: pd.Series, seed: int) -> dict:
    disc = bars.loc[disc_mask]
    hold = bars.loc[~disc_mask & (bars["datetime"] >= HOLDOUT_START)]

    vol_kw = _vol_kw(disc, bin_col)
    vol_means = _bin_means(disc, bin_col, "hl_atr")
    atr_means = _bin_means(disc, bin_col, "atr")
    persist_tbl, persist_stats = _persist_by_bin(disc, bin_col, seed)
    day, thr = _day_transition(bars, bin_col, disc_mask)
    day_disc = day[day["date"].isin(set(disc["date"]))]
    day_hold = day[day["date"].isin(set(hold["date"]))] if len(hold) else day.iloc[0:0]
    trans_tbl, trans_stats = _transition_by_bin(day_disc, seed + 1)

    # holdout descriptive
    hold_vol_kw = _vol_kw(hold, bin_col) if len(hold) else {}
    hold_persist_tbl, hold_persist_stats = (
        _persist_by_bin(hold, bin_col, seed + 2) if len(hold) else (pd.DataFrame(), {})
    )
    hold_trans_tbl, hold_trans_stats = (
        _transition_by_bin(day_hold, seed + 3) if len(day_hold) else (pd.DataFrame(), {})
    )

    return {
        "tag": tag,
        "vol_kw_discovery": vol_kw,
        "vol_bin_means": vol_means,
        "atr_bin_means": atr_means,
        "persist_bins": persist_tbl,
        "persist_stats": persist_stats,
        "transition_threshold_q75": thr,
        "transition_bins": trans_tbl,
        "transition_stats": trans_stats,
        "holdout": {
            "vol_kw": hold_vol_kw,
            "persist_stats": hold_persist_stats,
            "transition_stats": hold_trans_stats,
        },
        "tables": {
            "vol": vol_means,
            "persist": persist_tbl,
            "transition": trans_tbl,
            "hold_persist": hold_persist_tbl,
            "hold_transition": hold_trans_tbl,
        },
    }


def _family_pass(disc_sig: bool, range_ci_excl: bool) -> bool:
    return bool(disc_sig or range_ci_excl)


def main() -> None:
    load_config()
    text = HYP_PATH.read_text(encoding="utf-8")
    if "LOCKED" not in text:
        raise SystemExit("Lock H4 hypothesis first")

    print("prep bars + persistence...", flush=True)
    bars = _prep_bars(pd.read_parquet(DEFAULT_GOLD))
    disc_mask = bars["datetime"] <= DISCOVERY_END
    print(f"  n={len(bars)} disc={int(disc_mask.sum())}", flush=True)

    run_dir = start_run(
        tag="lunar_continuous_state_v1",
        cfg={
            "hypothesis": "docs/HYPOTHESIS_LUNAR_CONTINUOUS_STATE_v1.md",
            "bins": "8x45deg",
            "horizon_persist": HORIZON,
            "alpha": ALPHA,
            "placebo": "phi+90",
            "no_strategy": True,
        },
        notes="H4 lunar continuous → market state. All bins reported. No strategy.",
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(text, encoding="utf-8")

    print("analyze real φ...", flush=True)
    real = _analyze(bars, "bin", "real", disc_mask, SEED)
    print("analyze placebo φ+90...", flush=True)
    plac = _analyze(bars, "bin_placebo", "placebo", disc_mask, SEED + 100)

    for name, res in [("real", real), ("placebo", plac)]:
        write_frame(res["tables"]["vol"], run_dir / "artifacts" / f"table_vol_bins_{name}.csv")
        write_frame(res["tables"]["persist"], run_dir / "artifacts" / f"table_persist_bins_{name}.csv")
        write_frame(
            res["tables"]["transition"], run_dir / "artifacts" / f"table_transition_bins_{name}.csv"
        )

    # Verdict per locked rules
    A_sig = real["vol_kw_discovery"]["significant_alpha_0_01"]
    B_sig = real["persist_stats"]["chi2"]["significant_alpha_0_01"]
    B_range = real["persist_stats"].get("ci_excludes_0", False)
    C_sig = real["transition_stats"]["chi2"]["significant_alpha_0_01"]
    C_range = real["transition_stats"].get("ci_excludes_0", False)

    A_pass = _family_pass(A_sig, False)  # KW only for A
    B_pass = _family_pass(B_sig, B_range)
    C_pass = _family_pass(C_sig, C_range)

    # placebo weaker: not significant where real is, or smaller range
    def _weaker(real_s, plac_s, key_range=True):
        if real_s.get("chi2", {}).get("significant_alpha_0_01") and not plac_s.get("chi2", {}).get(
            "significant_alpha_0_01"
        ):
            return True
        if key_range and real_s.get("range") is not None and plac_s.get("range") is not None:
            return plac_s["range"] < real_s["range"]
        return not plac_s.get("chi2", {}).get("significant_alpha_0_01", False)

    families_ok = []
    if A_pass and (
        not plac["vol_kw_discovery"]["significant_alpha_0_01"]
        or (plac["vol_kw_discovery"]["p"] or 1) > (real["vol_kw_discovery"]["p"] or 0)
    ):
        families_ok.append("A_vol")
    if B_pass and _weaker(real["persist_stats"], plac["persist_stats"]):
        families_ok.append("B_persist")
    if C_pass and _weaker(real["transition_stats"], plac["transition_stats"]):
        families_ok.append("C_transition")

    any_pass = A_pass or B_pass or C_pass
    if not any_pass:
        verdict = "NULL"
    elif not families_ok:
        verdict = "UNSTABLE"  # structure but placebo as strong
    else:
        # holdout check: if holdout also significant same family → ok; if flat keep CANDIDATE soft
        hold_flat = True
        if "A_vol" in families_ok and real["holdout"]["vol_kw"].get("significant_alpha_0_01"):
            hold_flat = False
        if "B_persist" in families_ok and real["holdout"]["persist_stats"].get("chi2", {}).get(
            "significant_alpha_0_01"
        ):
            hold_flat = False
        verdict = "CANDIDATE" if families_ok else "UNSTABLE"
        if hold_flat and families_ok:
            # still candidate; note holdout descriptive
            pass

    answers = {
        "verdict": verdict,
        "A_vol_kw": real["vol_kw_discovery"],
        "A_placebo_kw": plac["vol_kw_discovery"],
        "B_persist": {
            "range": real["persist_stats"].get("range"),
            "ci": [real["persist_stats"].get("ci_low"), real["persist_stats"].get("ci_high")],
            "chi2": real["persist_stats"].get("chi2"),
        },
        "B_placebo": {
            "range": plac["persist_stats"].get("range"),
            "chi2": plac["persist_stats"].get("chi2"),
        },
        "C_transition": {
            "range": real["transition_stats"].get("range"),
            "ci": [real["transition_stats"].get("ci_low"), real["transition_stats"].get("ci_high")],
            "chi2": real["transition_stats"].get("chi2"),
            "threshold_q75": real["transition_threshold_q75"],
        },
        "C_placebo": {
            "range": plac["transition_stats"].get("range"),
            "chi2": plac["transition_stats"].get("chi2"),
        },
        "families_pass_discovery": {
            "A": A_pass,
            "B": B_pass,
            "C": C_pass,
        },
        "families_ok_vs_placebo": families_ok,
        "note": "No strategy. Do not pick a bin for entries.",
    }

    # JSON-safe dump (drop DataFrames)
    payload = {
        "answers": answers,
        "real_vol_kw": real["vol_kw_discovery"],
        "placebo_vol_kw": plac["vol_kw_discovery"],
        "real_persist_stats": {
            k: v for k, v in real["persist_stats"].items() if k != "chi2"
        }
        | {"chi2": real["persist_stats"].get("chi2")},
        "real_transition_stats": {
            k: v for k, v in real["transition_stats"].items() if k != "chi2"
        }
        | {"chi2": real["transition_stats"].get("chi2")},
        "placebo_persist_stats": plac["persist_stats"],
        "placebo_transition_stats": plac["transition_stats"],
        "holdout_real": real["holdout"],
    }
    (run_dir / "artifacts" / "lunar_continuous_diagnosis.json").write_text(
        json.dumps(payload, indent=2, default=str), encoding="utf-8"
    )

    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": verdict,
            "A_vol_p": real["vol_kw_discovery"].get("p"),
            "B_persist_range": real["persist_stats"].get("range"),
            "B_chi2_p": real["persist_stats"].get("chi2", {}).get("p"),
            "C_transition_range": real["transition_stats"].get("range"),
            "C_chi2_p": real["transition_stats"].get("chi2", {}).get("p"),
            "families_ok": families_ok,
        },
        run_dir,
    )

    summary_lines = [
        f"verdict={verdict}",
        f"A_vol KW p={real['vol_kw_discovery'].get('p')} sig={A_sig} | "
        f"placebo p={plac['vol_kw_discovery'].get('p')}",
        f"B_persist range={real['persist_stats'].get('range')} "
        f"CI=[{real['persist_stats'].get('ci_low')},{real['persist_stats'].get('ci_high')}] "
        f"chi2_p={real['persist_stats'].get('chi2', {}).get('p')}",
        f"C_trans range={real['transition_stats'].get('range')} "
        f"chi2_p={real['transition_stats'].get('chi2', {}).get('p')} | ok={families_ok}",
        "H4 locked. No strategy / no bin trading.",
    ]
    finalize_run(summary_lines, run_dir)
    log_block("LUNAR CONTINUOUS STATE H4", summary_lines)
    print(f"DONE {run_dir}")


if __name__ == "__main__":
    main()

"""OHLCV quality checks + CMD report."""

from __future__ import annotations

import pandas as pd

from tpie.logging_util import log, log_block


def validate_ohlcv(df: pd.DataFrame, expected_years: float = 10.0) -> dict:
    if df.empty:
        raise ValueError("OHLCV is empty")
    required = {"datetime", "open", "high", "low", "close"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"missing columns: {missing}")

    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    n_before = len(out)
    out = out.drop_duplicates("datetime")
    n_dupes = n_before - len(out)

    dt = out["datetime"]
    deltas = dt.diff().dropna()
    median_delta = deltas.median()
    # M15 gaps: flag deltas > 2 hours (weekend/holiday excluded roughly later)
    big_gaps = deltas[deltas > pd.Timedelta(hours=2)]
    span_days = (dt.iloc[-1] - dt.iloc[0]).total_seconds() / 86400.0
    span_years = span_days / 365.25

    report = {
        "rows": int(len(out)),
        "duplicates_removed": int(n_dupes),
        "datetime_min": str(dt.iloc[0]),
        "datetime_max": str(dt.iloc[-1]),
        "span_days": round(span_days, 1),
        "span_years": round(span_years, 2),
        "median_bar_delta": str(median_delta),
        "gaps_gt_2h": int(len(big_gaps)),
        "covers_expected_years": bool(span_years >= expected_years * 0.85),
    }

    log_block(
        "OHLCV VALIDATION",
        [
            f"rows={report['rows']}",
            f"range={report['datetime_min']} -> {report['datetime_max']}",
            f"span={report['span_years']} years ({report['span_days']} days)",
            f"duplicates_removed={report['duplicates_removed']}",
            f"median_bar_delta={report['median_bar_delta']}",
            f"gaps_>2h={report['gaps_gt_2h']} (weekends/holidays expected)",
            f"covers_~{expected_years}y={report['covers_expected_years']}",
        ],
    )
    if not report["covers_expected_years"]:
        log(
            f"WARNING: history span {report['span_years']}y < ~{expected_years * 0.85:.1f}y. "
            "Broker may limit available bars — continue with what you have or extend via CSV."
        )
    return report

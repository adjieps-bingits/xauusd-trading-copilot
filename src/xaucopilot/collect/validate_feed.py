"""Phase 0.5 — validate MT5 feed (symbol, TZ, integrity, spread). No indicators."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from tpie.mt5_data import init_mt5, resolve_symbol, shutdown_mt5
from xaucopilot import PROJECT_ROOT
from xaucopilot.collect.mt5_poller import fetch_tf
from xaucopilot.config import SYMBOL_CANDIDATES, TFS, WIB


def _expected_delta(tf: str) -> pd.Timedelta:
    return {
        "M5": pd.Timedelta(minutes=5),
        "M15": pd.Timedelta(minutes=15),
        "H1": pd.Timedelta(hours=1),
        "H4": pd.Timedelta(hours=4),
    }[tf]


def _gap_stats(df: pd.DataFrame, tf: str) -> dict:
    if len(df) < 3:
        return {"n": len(df), "gaps": 0, "gap_ratio": None}
    dt = pd.to_datetime(df["datetime"], utc=True).sort_values()
    deltas = dt.diff().dropna()
    exp = _expected_delta(tf)
    # allow weekend / session holes: count gaps > 2x expected as missing-ish
    gaps = int((deltas > exp * 2.5).sum())
    return {
        "n": int(len(df)),
        "gaps_gt_2_5x": gaps,
        "median_delta_sec": float(deltas.median().total_seconds()),
        "first": str(dt.iloc[0]),
        "last": str(dt.iloc[-1]),
        "sample_ohlc": {
            "datetime": str(dt.iloc[-1]),
            "open": float(df.iloc[-1]["open"]),
            "high": float(df.iloc[-1]["high"]),
            "low": float(df.iloc[-1]["low"]),
            "close": float(df.iloc[-1]["close"]),
        },
    }


def run_validation(mt5_path: str | None = None) -> dict:
    try:
        mt5 = __import__("MetaTrader5", fromlist=["*"])
    except ImportError as exc:
        now_utc = datetime.now(timezone.utc)
        now_wib = now_utc.astimezone(ZoneInfo(WIB))
        return {
            "generated_utc": now_utc.isoformat(),
            "generated_wib": now_wib.isoformat(),
            "verdict": "INVALID_OR_CHECK",
            "source": "MetaTrader5 package missing",
            "error": str(exc),
            "timezone_notes": {"wib": WIB, "now_utc": now_utc.isoformat(), "now_wib": now_wib.isoformat()},
            "timeframes": {},
            "decisions": {
                "feed_usable_for_collector": False,
                "next": "pip install MetaTrader5 && open Exness MT5 terminal, then re-run validation",
            },
        }

    try:
        init_mt5(mt5_path)
    except RuntimeError as exc:
        now_utc = datetime.now(timezone.utc)
        now_wib = now_utc.astimezone(ZoneInfo(WIB))
        return {
            "generated_utc": now_utc.isoformat(),
            "generated_wib": now_wib.isoformat(),
            "verdict": "INVALID_OR_CHECK",
            "source": "MetaTrader5 package present; terminal IPC failed",
            "error": str(exc),
            "timezone_notes": {"wib": WIB, "now_utc": now_utc.isoformat(), "now_wib": now_wib.isoformat()},
            "timeframes": {},
            "decisions": {
                "feed_usable_for_collector": False,
                "next": "Open Exness MT5 (x64) on this machine (or Navacloud VPS), login, enable Algo Trading, then: python scripts/copilot_validate_feed.py [--mt5-path PATH_TO_terminal64.exe]",
            },
        }

    try:
        symbol = resolve_symbol(SYMBOL_CANDIDATES)
        info = mt5.symbol_info(symbol)
        term = mt5.terminal_info()
        acc = mt5.account_info()
        now_utc = datetime.now(timezone.utc)
        now_wib = now_utc.astimezone(ZoneInfo(WIB))
        # broker/server time: MT5 tick time_msc if available
        tick = mt5.symbol_info_tick(symbol)
        tick_utc = (
            datetime.fromtimestamp(tick.time, tz=timezone.utc).isoformat()
            if tick is not None
            else None
        )

        per_tf = {}
        for tf in TFS:
            df = fetch_tf(symbol, tf)
            per_tf[tf] = _gap_stats(df, tf)
            per_tf[tf]["empty"] = bool(df.empty)

        digits = int(getattr(info, "digits", -1)) if info else -1
        point = float(getattr(info, "point", float("nan"))) if info else float("nan")
        spread = float(getattr(info, "spread", float("nan"))) if info else float("nan")
        # spread in price ≈ spread * point
        spread_price = spread * point if np.isfinite(spread) and np.isfinite(point) else None

        all_ok = all(not per_tf[tf]["empty"] and per_tf[tf]["n"] > 50 for tf in TFS)
        # heuristic: M5 median delta ~300s
        m5_ok = per_tf["M5"].get("median_delta_sec") is not None and abs(
            per_tf["M5"]["median_delta_sec"] - 300
        ) < 30

        verdict = "VALID" if all_ok and m5_ok else "INVALID_OR_CHECK"
        report = {
            "generated_utc": now_utc.isoformat(),
            "generated_wib": now_wib.isoformat(),
            "verdict": verdict,
            "source": "MetaTrader5 terminal (live)",
            "terminal": getattr(term, "name", None),
            "terminal_path": getattr(term, "path", None),
            "account": getattr(acc, "login", None),
            "server": getattr(acc, "server", None),
            "symbol": symbol,
            "digits": digits,
            "point": point,
            "spread_pts": spread,
            "spread_price_approx": spread_price,
            "timezone_notes": {
                "assumption": "MT5 bar 'time' converted as UTC epoch via tpie.mt5_data.rates_to_df",
                "hint": "Compare last M15 open time on chart vs sample_ohlc; if off by broker GMT offset, document offset here.",
                "now_utc": now_utc.isoformat(),
                "now_wib": now_wib.isoformat(),
                "last_tick_time_as_utc": tick_utc,
                "wib": WIB,
            },
            "timeframes": per_tf,
            "decisions": {
                "feed_usable_for_collector": all_ok,
                "m5_spacing_ok": bool(m5_ok),
                "next": "Phase 1 collector" if verdict == "VALID" else "Fix symbol/MT5/login before collector",
            },
        }
        return report
    finally:
        shutdown_mt5()


def write_markdown(report: dict, path: Path) -> None:
    lines = [
        "# DATA VALIDATION REPORT — XAUUSD Copilot",
        "",
        f"- generated_utc: `{report['generated_utc']}`",
        f"- generated_wib: `{report['generated_wib']}`",
        f"- **verdict: {report['verdict']}**",
        "",
        f"- error: `{report.get('error')}`" if report.get("error") else "",
        "",
        "## Source",
        "",
        f"- Source note: `{report.get('source')}`",
        f"- Terminal: `{report.get('terminal')}`",
        f"- Account: `{report.get('account')}` @ `{report.get('server')}`",
        f"- Symbol: **`{report.get('symbol')}`**",
        f"- Digits: `{report.get('digits')}` point=`{report.get('point')}`",
        f"- Spread: `{report.get('spread_pts')}` pts (~ price `{report.get('spread_price_approx')}`)",
        "",
        "## Timezone",
        "",
        "```json",
        json.dumps(report.get("timezone_notes"), indent=2),
        "```",
        "",
        "## Candle integrity",
        "",
    ]
    for tf, st in report.get("timeframes", {}).items():
        lines.append(f"### {tf}")
        lines.append("")
        lines.append(f"- n={st.get('n')} empty={st.get('empty')} gaps_gt_2.5x={st.get('gaps_gt_2_5x')}")
        lines.append(f"- median_delta_sec={st.get('median_delta_sec')}")
        lines.append(f"- range: `{st.get('first')}` → `{st.get('last')}`")
        lines.append(f"- sample OHLC: `{json.dumps(st.get('sample_ohlc'))}`")
        lines.append("")
    lines.extend(
        [
            "## Decision",
            "",
            "```json",
            json.dumps(report.get("decisions"), indent=2),
            "```",
            "",
            "Phase 0.5 only — no RSI/MACD/signals.",
            "",
        ]
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description="Copilot Phase 0.5 MT5 feed validation")
    p.add_argument("--mt5-path", default=None)
    p.add_argument(
        "--out",
        default=str(PROJECT_ROOT / "docs" / "DATA_VALIDATION_REPORT.md"),
    )
    args = p.parse_args()
    report = run_validation(args.mt5_path)
    out = Path(args.out)
    write_markdown(report, out)
    json_path = PROJECT_ROOT / "data" / "copilot" / "validation_last.json"
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(
        json.dumps(
            {
                "verdict": report["verdict"],
                "symbol": report.get("symbol"),
                "error": report.get("error"),
                "report": str(out),
                "json": str(json_path),
            },
            indent=2,
        )
    )
    return 0 if report["verdict"] == "VALID" else 2


if __name__ == "__main__":
    raise SystemExit(main())

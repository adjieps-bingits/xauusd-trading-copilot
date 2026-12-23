#!/usr/bin/env python
"""Smoke test for the Franz Framework persona (Phase 1-7 acceptance check).

Prints a single-cursor decision from Franz and Adjie Copilot Baseline,
asserts the no-future-leak invariant on the multi-timeframe frames, then
runs a short replay window through both personas via `run_replay`.

Research only — no MT5, no orders, no live Copilot state touched.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd

from strategies.personas import get_persona
from strategies.personas.mtf_data import frames_mtf
from strategies.personas.runner import run_replay
from xaucopilot.lab.replay import tape_bounds


def main() -> int:
    start, end = tape_bounds()
    cursor = pd.Timestamp(end) - pd.Timedelta(days=3)
    window_start = cursor - pd.Timedelta(days=14)

    print("=" * 60)
    print("FRANZ PERSONA SMOKE TEST")
    print("=" * 60)

    for name in ("franz_framework", "adjie_copilot"):
        persona = get_persona(name)
        dec = persona.decide(cursor)
        print(f"\n--- {persona.label} @ {cursor} ---")
        print(json.dumps({k: v for k, v in dec.items() if k != "layers"}, default=str, indent=2))

    frames = frames_mtf(cursor)
    for tf, df in frames.items():
        if df is not None and len(df):
            assert pd.Timestamp(df["datetime"].max()) <= cursor, f"leak on {tf}"
    print("\nNo-future-leak check: PASS (all MTF frames <= cursor)")

    print("\n" + "=" * 60)
    print(f"REPLAY WINDOW {window_start} -> {cursor}")
    print("=" * 60)
    for name in ("franz_framework", "adjie_copilot"):
        result = run_replay(
            strategy=name, symbol="XAUUSD", start_date=window_start, end_date=cursor, horizon_bars=96
        )
        print(f"\n--- {name} summary ---")
        print(json.dumps(result["summary"], default=str, indent=2))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

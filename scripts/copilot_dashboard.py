#!/usr/bin/env python
"""Launch Streamlit Market Radar."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
app = ROOT / "src" / "xaucopilot" / "app" / "streamlit_app.py"


def main() -> int:
    return subprocess.call(
        [sys.executable, "-m", "streamlit", "run", str(app), "--server.address", "0.0.0.0"],
        cwd=str(ROOT),
        env={**dict(**__import__("os").environ), "PYTHONPATH": str(ROOT / "src")},
    )


if __name__ == "__main__":
    raise SystemExit(main())

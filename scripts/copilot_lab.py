#!/usr/bin/env python
"""Local Trading Lab. Laptop only. Does not send orders."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "xaucopilot" / "app" / "lab_app.py"


def main() -> int:
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    print("Trading Lab lokal: http://127.0.0.1:8502", flush=True)
    print("Pilih mode di halaman: Adjie vs Copilot atau Adjie with Copilot.", flush=True)
    print("Bukan VPS. Tidak ada order.", flush=True)
    return subprocess.call(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(APP),
            "--server.address",
            "127.0.0.1",
            "--server.port",
            "8502",
            "--server.headless",
            "true",
            "--browser.gatherUsageStats",
            "false",
        ],
        cwd=str(ROOT),
        env=env,
    )


if __name__ == "__main__":
    raise SystemExit(main())

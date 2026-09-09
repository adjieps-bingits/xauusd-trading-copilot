#!/usr/bin/env python
"""Launch Streamlit Copilot publicly (0.0.0.0:8501) with password gate."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
app = ROOT / "src" / "xaucopilot" / "app" / "streamlit_app.py"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=int(os.environ.get("COPILOT_UI_PORT", "8501")))
    p.add_argument("--address", default=os.environ.get("COPILOT_UI_ADDRESS", "0.0.0.0"))
    args = p.parse_args()

    if not os.environ.get("COPILOT_UI_PASSWORD") and not (
        ROOT / ".streamlit" / "secrets.toml"
    ).exists():
        print(
            "WARNING: set COPILOT_UI_PASSWORD or create .streamlit/secrets.toml "
            "(from secrets.toml.example) before exposing publicly.",
            flush=True,
        )

    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    return subprocess.call(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(app),
            "--server.address",
            args.address,
            "--server.port",
            str(args.port),
            "--server.headless",
            "true",
        ],
        cwd=str(ROOT),
        env=env,
    )


if __name__ == "__main__":
    raise SystemExit(main())

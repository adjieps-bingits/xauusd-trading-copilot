"""Logging helpers for comprehensive CMD output."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def log(msg: str) -> None:
    print(f"[{ts()}] {msg}", flush=True)


def log_block(title: str, lines: list[str]) -> None:
    print("", flush=True)
    print("=" * 72, flush=True)
    print(f" {title}", flush=True)
    print("=" * 72, flush=True)
    for line in lines:
        print(f"  {line}", flush=True)
    print("=" * 72, flush=True)


def write_json(path: str | Path, payload: dict[str, Any]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return path

"""Experiment journal: every research pass is saved for trial-and-error history."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from tpie.logging_util import log, log_block
from tpie.pipeline import PROJECT_ROOT

EXPERIMENTS_ROOT = PROJECT_ROOT / "experiments"
LATEST_POINTER = EXPERIMENTS_ROOT / "LATEST.txt"
INDEX_CSV = EXPERIMENTS_ROOT / "index.csv"


def _now_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _git_hash() -> str:
    try:
        import subprocess

        out = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=str(PROJECT_ROOT),
            stderr=subprocess.DEVNULL,
            text=True,
        )
        return out.strip()
    except Exception:
        return "unknown"


def _file_sha256(path: Path) -> str | None:
    import hashlib

    if not path.exists() or not path.is_file():
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def start_run(
    tag: str,
    cfg: dict,
    notes: str = "",
    status: str = "EXPLORATORY",
) -> Path:
    """Create a new experiment folder and snapshot config."""
    EXPERIMENTS_ROOT.mkdir(parents=True, exist_ok=True)
    safe_tag = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in tag).strip("_") or "run"
    run_dir = EXPERIMENTS_ROOT / f"{_now_stamp()}_{safe_tag}"
    run_dir.mkdir(parents=True, exist_ok=False)
    (run_dir / "artifacts").mkdir()
    gold = PROJECT_ROOT / "data" / "gold" / "xauusd_m15_labeled.parquet"
    if not gold.exists():
        gold = PROJECT_ROOT / "data" / "gold" / "xauusd_m15_labeled.csv"
    raw = PROJECT_ROOT / "data" / "raw" / "xauusd_m15.csv"
    meta = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "tag": safe_tag,
        "status": status,
        "git_hash": _git_hash(),
        "dataset_raw_sha256_16": _file_sha256(raw),
        "dataset_gold_sha256_16": _file_sha256(gold),
        "label_semantics_version": (cfg.get("label") or {}).get("semantics_version"),
        "random_seed": (cfg.get("models") or {}).get("seed", 42),
        "notes": notes or None,
    }
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (run_dir / "notes.md").write_text(
        f"# {safe_tag}\n\n"
        f"- started_utc: `{meta['started_utc']}`\n"
        f"- status: `{status}`\n"
        f"- git_hash: `{meta['git_hash']}`\n"
        f"- notes: {notes or '(none)'}\n\n"
        "## Hypothesis\n\n"
        "(isi singkat: apa yang diuji di run ini)\n\n"
        "## Outcome\n\n"
        "(diisi otomatis / manual setelah analyze)\n",
        encoding="utf-8",
    )
    with open(run_dir / "config_snapshot.yaml", "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, sort_keys=False, allow_unicode=True)
    LATEST_POINTER.write_text(str(run_dir), encoding="utf-8")
    log(f"experiment started -> {run_dir} status={status}")
    return run_dir


def latest_run_dir() -> Path | None:
    if LATEST_POINTER.exists():
        p = Path(LATEST_POINTER.read_text(encoding="utf-8").strip())
        if p.exists():
            return p
    runs = sorted(EXPERIMENTS_ROOT.glob("*_*"), key=lambda x: x.name)
    return runs[-1] if runs else None


def save_artifact(src: str | Path, name: str | None = None, run_dir: Path | None = None) -> Path | None:
    run_dir = run_dir or latest_run_dir()
    if run_dir is None:
        return None
    src = Path(src)
    if not src.exists():
        return None
    dest = run_dir / "artifacts" / (name or src.name)
    shutil.copy2(src, dest)
    return dest


def write_metrics(metrics: dict[str, Any], run_dir: Path | None = None) -> Path | None:
    run_dir = run_dir or latest_run_dir()
    if run_dir is None:
        return None
    path = run_dir / "metrics.json"
    existing: dict[str, Any] = {}
    if path.exists():
        existing = json.loads(path.read_text(encoding="utf-8"))
    existing.update(metrics)
    existing["updated_utc"] = datetime.now(timezone.utc).isoformat()
    path.write_text(json.dumps(existing, indent=2, default=str), encoding="utf-8")
    return path


def append_note(text: str, run_dir: Path | None = None) -> None:
    run_dir = run_dir or latest_run_dir()
    if run_dir is None:
        return
    notes = run_dir / "notes.md"
    with open(notes, "a", encoding="utf-8") as f:
        f.write(f"\n### {datetime.now(timezone.utc).isoformat()}\n\n{text}\n")


def finalize_run(summary_lines: list[str], run_dir: Path | None = None) -> Path | None:
    """Write REPORT.md + update index.csv."""
    run_dir = run_dir or latest_run_dir()
    if run_dir is None:
        return None
    metrics_path = run_dir / "metrics.json"
    metrics = json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.exists() else {}
    report = [
        f"# Experiment report: {run_dir.name}",
        "",
        f"- finished_utc: `{datetime.now(timezone.utc).isoformat()}`",
        "",
        "## Summary",
        "",
        *[f"- {line}" for line in summary_lines],
        "",
        "## Metrics",
        "",
        "```json",
        json.dumps(metrics, indent=2, default=str),
        "```",
        "",
        "## Artifacts",
        "",
    ]
    arts = sorted((run_dir / "artifacts").glob("*"))
    report.extend([f"- `{a.name}`" for a in arts] or ["- (none)"])
    report_path = run_dir / "REPORT.md"
    report_path.write_text("\n".join(report) + "\n", encoding="utf-8")

    meta_path = run_dir / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    status = metrics.get("status") or meta.get("status") or "EXPLORATORY"
    if meta_path.exists():
        meta["status"] = status
        meta["finished_utc"] = datetime.now(timezone.utc).isoformat()
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    row = {
        "run_id": run_dir.name,
        "finished_utc": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "git_hash": meta.get("git_hash"),
        "label_semantics_version": meta.get("label_semantics_version"),
        "label_atr_multiple": metrics.get("label_atr_multiple"),
        "y_reversal_rate": metrics.get("y_reversal_rate"),
        "best_model": metrics.get("best_model"),
        "best_auc_valid": metrics.get("best_auc_valid"),
        "best_auc_test": metrics.get("best_auc_test"),
        "wf_auc_mean": metrics.get("wf_auc_mean"),
        "bt_profit_factor": metrics.get("bt_profit_factor"),
        "bt_return_pct": metrics.get("bt_return_pct"),
        "bt_max_dd_pct": metrics.get("bt_max_dd_pct"),
        "gate": metrics.get("gate"),
        "path": str(run_dir),
    }
    df = pd.DataFrame([row])
    if INDEX_CSV.exists():
        old = pd.read_csv(INDEX_CSV)
        df = pd.concat([old, df], ignore_index=True)
    df.to_csv(INDEX_CSV, index=False)
    append_note("## Outcome\n\n" + "\n".join(f"- {x}" for x in summary_lines), run_dir)
    log(f"experiment finalized -> {report_path}")
    return report_path


def list_runs(limit: int = 20) -> pd.DataFrame:
    if not INDEX_CSV.exists():
        return pd.DataFrame()
    df = pd.read_csv(INDEX_CSV)
    return df.tail(limit)


def print_journal(limit: int = 15) -> None:
    df = list_runs(limit=limit)
    if df.empty:
        log_block("EXPERIMENT JOURNAL", ["Belum ada run. Jalankan: python -m tpie research --tag nama"])
        return
    cols = [
        c
        for c in [
            "run_id",
            "y_reversal_rate",
            "best_model",
            "best_auc_test",
            "wf_auc_mean",
            "bt_profit_factor",
            "bt_return_pct",
            "gate",
        ]
        if c in df.columns
    ]
    log_block("EXPERIMENT JOURNAL (latest)", [df[cols].to_string(index=False)])
    latest = latest_run_dir()
    if latest:
        log(f"LATEST -> {latest}")

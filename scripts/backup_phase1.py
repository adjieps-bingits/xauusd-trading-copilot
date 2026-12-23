"""Phase 1 Stabilization Pre-Migration Backup.

Copies lab.db and existing reports/artifacts to a timestamped backup directory.
"""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_LAB = ROOT / "data" / "lab"
BACKUP_DIR = DATA_LAB / "backup" / f"pre_phase1_{datetime.now().strftime('%Y%m%d_%H%M%S')}"


def backup() -> None:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    lab_db = DATA_LAB / "lab.db"
    if lab_db.exists():
        shutil.copy2(lab_db, BACKUP_DIR / "lab.db")
        print(f"Backed up lab.db -> {BACKUP_DIR / 'lab.db'}")

    for name in ("copilot_sim.json", "tape_meta.json"):
        src = DATA_LAB / name
        if src.exists():
            shutil.copy2(src, BACKUP_DIR / name)
            print(f"Backed up {name} -> {BACKUP_DIR / name}")

    print("Backup completed successfully.")


if __name__ == "__main__":
    backup()

"""Stamp pre-harden runs in experiments/index.csv (append status; never delete)."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "experiments" / "index.csv"
STATUS_VAL = "PRE-HARDEN / INVALID FOR EVIDENCE"


def main() -> None:
    if not INDEX.exists():
        print("no index.csv — nothing to stamp")
        return
    df = pd.read_csv(INDEX)
    if "status" not in df.columns:
        df["status"] = STATUS_VAL
    else:
        blank = df["status"].isna() | (df["status"].astype(str).str.strip() == "")
        # only stamp rows that look pre-harden (before first_hit lock evening)
        df.loc[blank, "status"] = STATUS_VAL
        # force-stamp known pre-harden if status still exploratory from old runs
        pre = ~df["run_id"].astype(str).str.contains("first_hit|label_grid|post_harden", case=False, na=False)
        # don't overwrite newer statuses that are already explicit VALID etc.
        soft = df["status"].astype(str).isin(["EXPLORATORY", STATUS_VAL, "nan"])
        df.loc[pre & soft, "status"] = STATUS_VAL
    df.to_csv(INDEX, index=False)
    print(f"stamped {len(df)} rows -> {INDEX}")
    print(df[["run_id", "status"]].tail(10).to_string(index=False))


if __name__ == "__main__":
    main()

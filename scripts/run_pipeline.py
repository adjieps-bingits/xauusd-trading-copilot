#!/usr/bin/env python
"""Full offline research path after data/raw/xauusd_m15.csv exists.

Prefer: python -m tpie research --tag ... --notes ...
This script only builds once if you still need silver/gold from raw.
"""

from __future__ import annotations

import sys

from tpie.cli import main


def _run(argv: list[str]) -> None:
    code = main(argv)
    if code != 0:
        raise SystemExit(code)


if __name__ == "__main__":
    extra = sys.argv[1:]
    if extra:
        raise SystemExit(main(extra))
    # One-shot: build features then documented research pass
    _run(["build", "--families", "technical,fibonacci,cycle,gann"])
    _run(
        [
            "research",
            "--tag",
            "pipeline_full",
            "--notes",
            "scripts/run_pipeline.py default pass",
            "--skip-label",  # build already labeled
        ]
    )

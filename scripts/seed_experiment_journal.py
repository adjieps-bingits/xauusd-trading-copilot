"""One-shot: seed experiments/ from prior learnings + current gold artifacts."""

from __future__ import annotations

import json

import pandas as pd
import yaml

from tpie.analyze import analyze_ablation, analyze_backtest, analyze_walk_forward
from tpie.experiment_log import (
    EXPERIMENTS_ROOT,
    INDEX_CSV,
    finalize_run,
    save_artifact,
    start_run,
    write_metrics,
)
from tpie.pipeline import PROJECT_ROOT
from tpie.utils import load_config


def main() -> None:
    cfg = load_config()
    EXPERIMENTS_ROOT.mkdir(parents=True, exist_ok=True)

    run1 = EXPERIMENTS_ROOT / "20260907_000001_loose_label_atr0p5"
    if not run1.exists():
        run1.mkdir(parents=True)
        (run1 / "artifacts").mkdir(exist_ok=True)
        (run1 / "notes.md").write_text(
            "# loose_label_atr0p5\n\nRetrospective seed from first real-data pass.\n",
            encoding="utf-8",
        )
        c = dict(cfg)
        c["label"] = {
            **cfg["label"],
            "atr_multiple": 0.5,
            "approach_bars": 8,
            "approach_min_atr": 0.0,
        }
        with open(run1 / "config_snapshot.yaml", "w", encoding="utf-8") as f:
            yaml.safe_dump(c, f, sort_keys=False)
        metrics = {
            "y_reversal_rate": 0.84,
            "label_atr_multiple": 0.5,
            "best_model": "C",
            "best_auc_test": 0.596,
            "wf_auc_mean": 0.60,
            "bt_profit_factor": 0.5,
            "bt_return_pct": -87.0,
            "bt_max_dd_pct": 90.0,
            "gate": "FAIL",
            "note": "retrospective approx; accuracy~84% was class-imbalance illusion",
        }
        (run1 / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
        (run1 / "REPORT.md").write_text(
            "# Experiment report: loose_label_atr0p5\n\n"
            "Retrospective. GATE=FAIL. Label too easy (~84% positives).\n",
            encoding="utf-8",
        )

    run2 = start_run(
        "tight_label_atr1p5_baseline",
        cfg,
        notes="Seed from existing gold after label tighten; archive before next research runs",
    )
    gold = PROJECT_ROOT / "data" / "gold"
    for name in [
        "ablation_results.csv",
        "walk_forward.csv",
        "backtest_trades.csv",
        "backtest_summary.json",
        "summary.json",
    ]:
        p = gold / name
        if p.exists():
            save_artifact(p, run_dir=run2)

    abl = pd.read_csv(gold / "ablation_results.csv")
    a = analyze_ablation(abl)
    wf = pd.read_csv(gold / "walk_forward.csv")
    w = analyze_walk_forward(wf)
    bt = json.loads((gold / "backtest_summary.json").read_text(encoding="utf-8"))
    b = analyze_backtest(bt)
    best_auc = None
    if a.get("deltas"):
        best_auc = max((d.get("auc") or 0) for d in a["deltas"])
    pos = None
    if "positive_rate" in abl.columns:
        te = abl[abl["split"] == "test"]
        if not te.empty:
            pos = float(te["positive_rate"].iloc[0])

    write_metrics(
        {
            "y_reversal_rate": pos,
            "label_atr_multiple": cfg["label"].get("atr_multiple"),
            "best_model": a.get("best_model"),
            "best_auc_test": best_auc,
            "ablation_verdict": a.get("verdict_id"),
            "wf_auc_mean": w.get("auc_mean"),
            "wf_auc_std": w.get("auc_std"),
            "wf_note": "possibly STALE from pre-tighten label if fold positive_rate~0.84",
            "bt_n_trades": bt.get("n_trades"),
            "bt_winrate": bt.get("winrate"),
            "bt_profit_factor": bt.get("profit_factor"),
            "bt_return_pct": bt.get("return_pct"),
            "bt_max_dd_pct": bt.get("max_drawdown_pct"),
            "gate": b.get("gate"),
        },
        run_dir=run2,
    )
    finalize_run(
        [
            f"best_model={a.get('best_model')} auc={best_auc}",
            f"wf_auc_mean={w.get('auc_mean')} (check stale)",
            f"backtest PF={bt.get('profit_factor')} return={bt.get('return_pct')}%",
            f"GATE={b.get('gate')}",
        ],
        run2,
    )

    retro = pd.DataFrame(
        [
            {
                "run_id": run1.name,
                "finished_utc": "2026-09-07T00:00:01+00:00",
                "label_atr_multiple": 0.5,
                "y_reversal_rate": 0.84,
                "best_model": "C",
                "best_auc_test": 0.596,
                "wf_auc_mean": 0.60,
                "bt_profit_factor": 0.5,
                "bt_return_pct": -87.0,
                "bt_max_dd_pct": 90.0,
                "gate": "FAIL",
                "path": str(run1),
            }
        ]
    )
    cur = pd.read_csv(INDEX_CSV) if INDEX_CSV.exists() else pd.DataFrame()
    if not cur.empty:
        cur = cur[cur["run_id"] != run1.name]
        # keep only latest finalize for run2 if duplicates
        cur = cur.drop_duplicates(subset=["run_id"], keep="last")
        out = pd.concat([retro, cur], ignore_index=True)
    else:
        out = retro
    out.to_csv(INDEX_CSV, index=False)
    print("seeded", run1.name)
    print("seeded", run2.name)
    print(out[["run_id", "best_auc_test", "bt_profit_factor", "gate"]].to_string(index=False))


if __name__ == "__main__":
    main()

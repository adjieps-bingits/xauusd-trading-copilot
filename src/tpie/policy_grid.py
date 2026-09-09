"""VALID-only policy grid on a trained model (TEST locked).

Selection rules locked in config/policy_grid.yaml BEFORE reading results.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from tpie.backtest import _simulate, load_best_model
from tpie.experiment_log import finalize_run, start_run, write_metrics
from tpie.logging_util import log, log_block
from tpie.models.ablation import chronological_split, run_ablation
from tpie.pipeline import PROJECT_ROOT, write_frame
from tpie.utils import load_config

DEFAULT_POLICY_GRID = PROJECT_ROOT / "config" / "policy_grid.yaml"


def load_policy_grid_config(path: str | Path | None = None) -> dict:
    path = Path(path) if path else DEFAULT_POLICY_GRID
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _eligible(row: dict, sel: dict) -> bool:
    c = sel.get("constraints") or {}
    n = int(row.get("n_trades") or 0)
    if n < int(c.get("min_trades", 0)):
        return False
    dd = row.get("max_drawdown_pct")
    if dd is not None and dd > float(c.get("max_dd_pct", 100)):
        return False
    pf = row.get("profit_factor")
    if pf is None:
        return False
    if pf < float(c.get("min_profit_factor", 0.0)):
        return False
    return True


def select_policy(results: pd.DataFrame, sel: dict) -> dict[str, Any]:
    if results.empty:
        return {"winner": None, "reason": "empty"}
    rows = []
    for _, r in results.iterrows():
        d = r.to_dict()
        d["eligible"] = _eligible(d, sel)
        rows.append(d)
    df = pd.DataFrame(rows)
    ok = df[df["eligible"]]
    metric = str(sel.get("metric", "profit_factor"))
    if ok.empty:
        # least-bad among those with enough trades (still not a deploy winner)
        soft = df[df["n_trades"] >= int((sel.get("constraints") or {}).get("min_trades", 1))]
        if soft.empty:
            return {"winner": None, "reason": "no cell with enough trades", "eligible_count": 0}
        soft = soft.sort_values(metric, ascending=False)
        worst = soft.iloc[0]
        return {
            "winner": None,
            "least_bad": {
                "cell_id": worst["cell_id"],
                "profit_factor": worst.get("profit_factor"),
                "return_pct": worst.get("return_pct"),
                "n_trades": int(worst["n_trades"]),
            },
            "reason": "no cell passed constraints; least_bad by metric reported only",
            "eligible_count": 0,
        }
    ok = ok.sort_values(metric, ascending=False)
    w = ok.iloc[0]
    return {
        "winner": {
            "cell_id": w["cell_id"],
            "min_probability": float(w["min_probability"]),
            "session_mode": w["session_mode"],
            "profit_factor": float(w["profit_factor"]),
            "return_pct": float(w["return_pct"]),
            "max_drawdown_pct": float(w["max_drawdown_pct"]),
            "n_trades": int(w["n_trades"]),
            "avg_r": float(w["avg_r"]) if pd.notna(w.get("avg_r")) else None,
        },
        "reason": f"max {metric} among constraint-passers; eligible={len(ok)}",
        "eligible_count": int(len(ok)),
    }


def run_policy_grid(
    cfg: dict,
    grid_cfg: dict | None = None,
    *,
    tag: str = "policy_grid",
    gold: Path | None = None,
) -> tuple[pd.DataFrame, dict, Path]:
    grid_cfg = grid_cfg or load_policy_grid_config()
    sel = grid_cfg["selection"]
    if str(sel.get("split", "valid")) != "valid":
        raise ValueError("policy grid must use split=valid (TEST locked).")
    if sel.get("use_test", False):
        raise ValueError("use_test must be false")

    gold = gold or (PROJECT_ROOT / "data" / "gold" / "dataset.parquet")
    df = pd.read_parquet(gold)
    model, meta = load_best_model()
    feats = meta["features"]
    splits = chronological_split(df, cfg)
    part = splits["valid"].dropna(subset=feats + ["approach_dir", "atr", "close", "high", "low"]).copy()
    part = part.reset_index(drop=True)
    proba = model.predict_proba(part[feats])[:, 1]

    bt = cfg.get("backtest", {})
    run_dir = start_run(
        tag=tag,
        cfg={**cfg, "policy_grid": grid_cfg},
        notes="Policy grid VALID-only; TEST locked. Trading metrics not AUC.",
        status="EXPLORATORY",
    )

    rows = []
    for min_p in grid_cfg["min_probability"]:
        for session in grid_cfg["session_mode"]:
            cell_id = f"p{min_p}_sess_{session}"
            log(f"policy-grid {cell_id}")
            _, summary = _simulate(
                part,
                proba,
                min_p=float(min_p),
                sl_atr=float(bt.get("sl_atr", 1.0)),
                tp_atr=float(bt.get("tp_atr", 1.5)),
                max_hold=int(bt.get("max_hold_bars", 16)),
                spread=float(bt.get("spread_price", 0.30)),
                one_position=bool(bt.get("one_position", True)),
                start_equity=float(bt.get("starting_equity", 10000.0)),
                risk_pct=float(bt.get("risk_per_trade_pct", 1.0)),
                cooldown_bars=int(grid_cfg.get("cooldown_bars", bt.get("cooldown_bars", 0))),
                side_mode=str(grid_cfg.get("side_mode", "fade")),
                session_mode=str(session),
                max_fib_dist_atr=(
                    None
                    if grid_cfg.get("max_fib_dist_atr") is None
                    else float(grid_cfg["max_fib_dist_atr"])
                ),
            )
            rows.append(
                {
                    "cell_id": cell_id,
                    "min_probability": float(min_p),
                    "session_mode": session,
                    "split": "valid",
                    "test_touched": False,
                    "model_name": meta.get("model_name"),
                    "n_trades": summary.get("n_trades", 0),
                    "winrate": summary.get("winrate"),
                    "avg_r": summary.get("avg_r"),
                    "profit_factor": summary.get("profit_factor"),
                    "return_pct": summary.get("return_pct"),
                    "max_drawdown_pct": summary.get("max_drawdown_pct"),
                    "net_pnl": summary.get("net_pnl"),
                    "message": summary.get("message"),
                }
            )

    results = pd.DataFrame(rows)
    decision = select_policy(results, sel)
    if not results.empty:
        results["eligible"] = [_eligible(r.to_dict(), sel) for _, r in results.iterrows()]

    write_frame(results, run_dir / "artifacts" / "policy_grid_results.csv")
    (run_dir / "artifacts" / "policy_grid_decision.json").write_text(
        json.dumps(decision, indent=2), encoding="utf-8"
    )
    write_metrics(
        {
            "status": "EXPLORATORY" if not decision.get("winner") else "VALID_CANDIDATE",
            "bt_profit_factor": (decision.get("winner") or decision.get("least_bad") or {}).get(
                "profit_factor"
            ),
            "bt_return_pct": (decision.get("winner") or decision.get("least_bad") or {}).get(
                "return_pct"
            ),
            "gate": "PASS" if decision.get("winner") else "FAIL",
            "policy_winner": (decision.get("winner") or {}).get("cell_id"),
        },
        run_dir,
    )
    lines = [
        f"cells={len(results)} eligible={decision.get('eligible_count')}",
        f"winner={decision.get('winner')}",
        f"least_bad={decision.get('least_bad')}",
        f"reason={decision.get('reason')}",
        "TEST locked.",
    ]
    finalize_run(lines, run_dir)
    log_block("POLICY GRID DECISION", lines)
    return results, decision, run_dir


def run_barrier_proof_pass(
    cfg: dict | None = None,
    *,
    tag: str = "barrier_proof",
    skip_ablation: bool = False,
) -> Path:
    """Relabel barrier → train A–E on y_barrier_win (valid lock) → policy grid VALID."""
    from tpie.labels import add_reversal_labels
    from tpie.labels.barrier import add_barrier_labels
    from tpie.pipeline import DEFAULT_GOLD, DEFAULT_SILVER

    cfg = cfg or load_config()
    silver = pd.read_parquet(DEFAULT_SILVER)
    drop = [
        c
        for c in silver.columns
        if c.startswith("y_")
        or c
        in {
            "approach_dir",
            "fwd_max_up_atr",
            "fwd_max_down_atr",
            "first_hit_dir",
            "label_ambiguous",
            "barrier_hit",
        }
    ]
    base = silver.drop(columns=drop, errors="ignore")
    labeled = add_reversal_labels(base, cfg)
    labeled = add_barrier_labels(labeled, cfg)
    write_frame(labeled, DEFAULT_GOLD)
    y = labeled["y_barrier_win"]
    log(
        f"barrier labels: labeled={int(y.notna().sum())} rate={float(y.mean(skipna=True)):.4f}"
    )

    if not skip_ablation:
        # Only A–D by default for speed; E optional if astro present
        ladder = copy.deepcopy(cfg["models"]["ladder"])
        if "E" in ladder and not any(c.endswith("_deg") for c in labeled.columns):
            ladder.pop("E", None)
        cfg_ab = {**cfg, "models": {**cfg["models"], "ladder": ladder}}
        results = run_ablation(
            labeled,
            cfg_ab,
            target="y_barrier_win",
            save_best_dir=PROJECT_ROOT / "models",
        )
        write_frame(results, PROJECT_ROOT / "data" / "gold" / "ablation_barrier.csv")
        log_block(
            "BARRIER ABLATION (VALID selection)",
            [
                results[results["split"] == "valid"][["model", "auc", "n_features"]].to_string(
                    index=False
                )
            ],
        )

    _, decision, run_dir = run_policy_grid(cfg, tag=tag)
    return run_dir

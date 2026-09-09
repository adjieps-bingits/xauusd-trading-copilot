"""Label grid on VALID only (TEST locked). Model A = control.

Selection rules are locked in config BEFORE looking at results — see
config/label_grid.yaml and docs/LABEL_GRID.md.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from tpie.experiment_log import finalize_run, start_run, write_metrics
from tpie.labels import add_reversal_labels
from tpie.logging_util import log, log_block
from tpie.models.ablation import (
    apply_label_horizon_purge,
    evaluate_binary,
    fit_classifier,
    resolve_feature_columns,
)
from tpie.pipeline import PROJECT_ROOT, write_frame
from tpie.splits import resolve_split_bounds


DEFAULT_GRID_CONFIG = PROJECT_ROOT / "config" / "label_grid.yaml"

# M15 bar equivalents (documented; grid file is source of truth)
HORIZON_HOURS_TO_BARS = {1: 4, 2: 8, 4: 16, 8: 32}


def load_label_grid_config(path: str | Path | None = None) -> dict:
    path = Path(path) if path else DEFAULT_GRID_CONFIG
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _label_stats(series: pd.Series) -> dict[str, float]:
    n = int(len(series))
    n_lab = int(series.notna().sum())
    n_pos = int((series == 1).sum())
    rate = float(series.mean(skipna=True)) if n_lab else float("nan")
    return {
        "n_rows": n,
        "n_labeled": n_lab,
        "n_excluded": n - n_lab,
        "exclude_frac": (n - n_lab) / n if n else float("nan"),
        "positive_rate": rate,
        "n_positive": n_pos,
    }


def _passes_constraints(row: dict, sel: dict) -> bool:
    c = sel.get("constraints") or {}
    if row.get("valid_n_labeled", 0) < int(c.get("min_valid_labeled", 0)):
        return False
    pr = row.get("valid_positive_rate")
    if pr is None or pd.isna(pr):
        return False
    if pr < float(c.get("min_positive_rate", 0.0)):
        return False
    if pr > float(c.get("max_positive_rate", 1.0)):
        return False
    if row.get("valid_exclude_frac", 1.0) > float(c.get("max_exclude_frac", 1.0)):
        return False
    if row.get("valid_auc") is None or pd.isna(row.get("valid_auc")):
        return False
    return True


def select_winner(results: pd.DataFrame, sel: dict) -> dict[str, Any]:
    """Apply locked selection rule. Never uses test metrics."""
    if results.empty:
        return {"winner": None, "reason": "empty results"}

    eligible = []
    for _, r in results.iterrows():
        row = r.to_dict()
        row["eligible"] = _passes_constraints(row, sel)
        eligible.append(row)
    elig_df = pd.DataFrame(eligible)
    ok = elig_df[elig_df["eligible"]]
    if ok.empty:
        return {
            "winner": None,
            "reason": "no cell passed constraints",
            "eligible_count": 0,
        }

    metric = str(sel.get("metric", "valid_auc"))
    tie_eps = float(sel.get("auc_tie_epsilon", 0.005))
    ok = ok.sort_values(metric, ascending=False)
    best_auc = float(ok.iloc[0][metric])
    tied = ok[ok[metric] >= best_auc - tie_eps]
    tie_break = str(sel.get("tie_break", "more_valid_labeled"))
    if tie_break == "more_valid_labeled":
        winner_row = tied.sort_values("valid_n_labeled", ascending=False).iloc[0]
    elif tie_break == "closer_to_balanced":
        tied = tied.assign(_bal=(tied["valid_positive_rate"] - 0.5).abs())
        winner_row = tied.sort_values(["_bal", "valid_n_labeled"], ascending=[True, False]).iloc[0]
    else:
        winner_row = ok.iloc[0]

    return {
        "winner": {
            "cell_id": winner_row["cell_id"],
            "horizon_bars": int(winner_row["horizon_bars"]),
            "horizon_hours": float(winner_row["horizon_hours"]),
            "atr_multiple": float(winner_row["atr_multiple"]),
            "valid_auc": float(winner_row["valid_auc"]),
            "valid_n_labeled": int(winner_row["valid_n_labeled"]),
            "valid_positive_rate": float(winner_row["valid_positive_rate"]),
        },
        "reason": (
            f"max {metric} among constraint-passers; "
            f"tie_break={tie_break} eps={tie_eps}; eligible={len(ok)}"
        ),
        "eligible_count": int(len(ok)),
        "best_auc": best_auc,
    }


def run_label_grid(
    silver: pd.DataFrame,
    cfg: dict,
    grid_cfg: dict | None = None,
    *,
    tag: str = "label_grid",
) -> tuple[pd.DataFrame, dict[str, Any], Path]:
    """Evaluate each label cell with Model A; select on VALID only."""
    grid_cfg = grid_cfg or load_label_grid_config()
    cells = grid_cfg["cells"]
    sel = grid_cfg["selection"]
    if sel.get("use_test", False):
        raise ValueError("label grid must keep use_test=false (TEST locked).")

    families = list(sel.get("control_families") or ["technical"])
    seed = int((cfg.get("models") or {}).get("seed", 42))
    bounds = resolve_split_bounds(cfg)

    run_dir = start_run(
        tag=tag,
        cfg={**cfg, "label_grid": grid_cfg},
        notes="Label grid VALID-only; Model A control; TEST locked.",
        status="EXPLORATORY",
    )

    # Drop prior label cols so re-label is clean
    drop_cols = [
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
        }
    ]
    base = silver.drop(columns=drop_cols, errors="ignore")

    rows: list[dict] = []
    for i, cell in enumerate(cells):
        h_hours = float(cell["horizon_hours"])
        atr_m = float(cell["atr_multiple"])
        h_bars = int(cell.get("horizon_bars") or HORIZON_HOURS_TO_BARS[int(h_hours)])
        cell_id = f"H{h_hours:g}h_ATR{atr_m:g}"
        log(f"label-grid cell {i + 1}/{len(cells)} {cell_id} bars={h_bars}")

        cell_cfg = copy.deepcopy(cfg)
        cell_cfg["label"] = {
            **cell_cfg.get("label", {}),
            "horizon_bars": h_bars,
            "atr_multiple": atr_m,
            "mode": "first_touch",
            "neither_hit": "exclude",
            "dual_hit_same_bar": "exclude",
            "semantics_version": cell_cfg.get("label", {}).get("semantics_version", "first_hit_v1"),
        }

        labeled = add_reversal_labels(base, cell_cfg)
        ordered = labeled.sort_values("datetime").reset_index(drop=True)
        dt = pd.to_datetime(ordered["datetime"], utc=True)
        train = apply_label_horizon_purge(
            ordered, dt <= bounds["train_end"], bounds["train_end"], h_bars
        )
        valid = apply_label_horizon_purge(
            ordered,
            (dt > bounds["train_end"]) & (dt <= bounds["valid_end"]),
            bounds["valid_end"],
            h_bars,
        )

        feats = resolve_feature_columns(ordered, families)
        target = "y_reversal"
        train_xy = train.dropna(subset=feats + [target])
        valid_xy = valid.dropna(subset=feats + [target])
        vstats = _label_stats(valid[target] if target in valid.columns else pd.Series(dtype=float))
        tstats = _label_stats(train[target] if target in train.columns else pd.Series(dtype=float))

        row: dict[str, Any] = {
            "cell_id": cell_id,
            "horizon_hours": h_hours,
            "horizon_bars": h_bars,
            "atr_multiple": atr_m,
            "n_features": len(feats),
            "train_n_labeled": tstats["n_labeled"],
            "train_positive_rate": tstats["positive_rate"],
            "valid_n_rows": vstats["n_rows"],
            "valid_n_labeled": vstats["n_labeled"],
            "valid_exclude_frac": vstats["exclude_frac"],
            "valid_positive_rate": vstats["positive_rate"],
            "valid_auc": None,
            "valid_accuracy": None,
            "valid_precision": None,
            "test_touched": False,
            "error": None,
        }

        if not feats or train_xy.empty or valid_xy.empty:
            row["error"] = "empty train/valid or no features"
            rows.append(row)
            continue

        model = fit_classifier(
            train_xy[feats],
            train_xy[target].astype(int),
            valid_xy[feats],
            valid_xy[target].astype(int),
            seed=seed,
        )
        proba = model.predict_proba(valid_xy[feats])[:, 1]
        m = evaluate_binary(valid_xy[target].to_numpy(), proba)
        row["valid_auc"] = m.get("auc")
        row["valid_accuracy"] = m.get("accuracy")
        row["valid_precision"] = m.get("precision")
        rows.append(row)

    results = pd.DataFrame(rows)
    decision = select_winner(results, sel)
    # mark eligible on frame for artifact
    if not results.empty:
        results["eligible"] = [
            _passes_constraints(r.to_dict(), sel) for _, r in results.iterrows()
        ]

    out_csv = run_dir / "artifacts" / "label_grid_results.csv"
    write_frame(results, out_csv)
    decision_path = run_dir / "artifacts" / "label_grid_decision.json"
    decision_path.write_text(json.dumps(decision, indent=2), encoding="utf-8")

    # Recommended label snippet (does not mutate experiment.yaml unless apply)
    rec_path = run_dir / "artifacts" / "recommended_label.yaml"
    if decision.get("winner"):
        w = decision["winner"]
        rec = {
            "label": {
                "semantics_locked": True,
                "semantics_version": cfg.get("label", {}).get("semantics_version", "first_hit_v1"),
                "horizon_bars": w["horizon_bars"],
                "atr_multiple": w["atr_multiple"],
                "mode": "first_touch",
                "neither_hit": "exclude",
                "dual_hit_same_bar": "exclude",
                "selected_by": "label_grid_valid_only",
                "cell_id": w["cell_id"],
            }
        }
        rec_path.write_text(yaml.safe_dump(rec, sort_keys=False), encoding="utf-8")

    write_metrics(
        {
            "status": "EXPLORATORY",
            "best_auc_valid": (decision.get("winner") or {}).get("valid_auc"),
            "label_grid_winner": (decision.get("winner") or {}).get("cell_id"),
            "label_atr_multiple": (decision.get("winner") or {}).get("atr_multiple"),
            "y_reversal_rate": (decision.get("winner") or {}).get("valid_positive_rate"),
        },
        run_dir,
    )

    lines = [
        f"cells={len(results)} eligible={decision.get('eligible_count')}",
        f"winner={decision.get('winner')}",
        f"reason={decision.get('reason')}",
        "TEST never used for selection.",
    ]
    finalize_run(lines, run_dir)
    log_block("LABEL GRID DECISION", lines)
    return results, decision, run_dir


def apply_recommended_label(cfg_path: Path, recommended_yaml: Path) -> None:
    """Merge winner label keys into experiment.yaml (explicit apply only)."""
    with open(cfg_path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    with open(recommended_yaml, encoding="utf-8") as f:
        rec = yaml.safe_load(f)
    label_rec = rec.get("label") or {}
    keep_approach = {
        k: cfg["label"][k]
        for k in ("approach_bars", "approach_min_atr", "label_flat_approach", "atr_period")
        if k in cfg.get("label", {})
    }
    cfg["label"] = {**cfg.get("label", {}), **keep_approach, **label_rec}
    with open(cfg_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, sort_keys=False, allow_unicode=True)

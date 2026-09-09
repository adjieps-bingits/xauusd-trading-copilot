"""One research pass: label -> ablation -> walk-forward -> backtest -> analyze -> journal."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from tpie.analyze import analyze_ablation, analyze_walk_forward
from tpie.backtest import print_backtest_report, run_backtest
from tpie.experiment_log import (
    EXPERIMENTS_ROOT,
    append_note,
    finalize_run,
    save_artifact,
    start_run,
    write_metrics,
)
from tpie.labels import add_reversal_labels
from tpie.logging_util import log, log_block, write_json
from tpie.models import run_ablation, walk_forward
from tpie.pipeline import DEFAULT_GOLD, DEFAULT_SILVER, PROJECT_ROOT, write_frame
from tpie.utils import load_config


def _read_table(path: Path) -> pd.DataFrame:
    if path.suffix.lower() in {".parquet", ".pq"}:
        return pd.read_parquet(path)
    return pd.read_csv(path)


def run_research_pass(
    tag: str,
    notes: str = "",
    *,
    do_label: bool = True,
    do_ablation: bool = True,
    do_walk_forward: bool = True,
    do_backtest: bool = True,
    families_wf: list[str] | None = None,
    min_probability: float | None = None,
    sl_atr: float | None = None,
    tp_atr: float | None = None,
    spread_price: float | None = None,
    split: str | None = None,
    cooldown_bars: int | None = None,
    side_mode: str | None = None,
    target: str = "y_reversal",
    session_mode: str | None = None,
    max_fib_dist_atr: float | None = None,
) -> Path:
    cfg = load_config()
    bt = dict(cfg.get("backtest", {}))
    if min_probability is not None:
        bt["min_probability"] = min_probability
    if sl_atr is not None:
        bt["sl_atr"] = sl_atr
    if tp_atr is not None:
        bt["tp_atr"] = tp_atr
    if spread_price is not None:
        bt["spread_price"] = spread_price
    if split is not None:
        bt["split"] = split
    if cooldown_bars is not None:
        bt["cooldown_bars"] = cooldown_bars
    if side_mode is not None:
        bt["side_mode"] = side_mode
    if session_mode is not None:
        bt["session_mode"] = session_mode
    if max_fib_dist_atr is not None:
        bt["max_fib_dist_atr"] = max_fib_dist_atr
    cfg = {**cfg, "backtest": bt}

    run_dir = start_run(tag=tag, cfg=cfg, notes=notes, status="EXPLORATORY")
    append_note(
        f"Hypothesis / focus: {notes or tag}\n\n"
        f"Label: atr_multiple={cfg['label'].get('atr_multiple')} "
        f"approach_bars={cfg['label'].get('approach_bars')} "
        f"approach_min_atr={cfg['label'].get('approach_min_atr')}\n"
        f"Backtest: split={bt.get('split')} min_prob={bt.get('min_probability')} "
        f"sl_atr={bt.get('sl_atr')} tp_atr={bt.get('tp_atr')} "
        f"spread={bt.get('spread_price')} cooldown={bt.get('cooldown_bars', 0)} "
        f"side={bt.get('side_mode', 'fade')} target={target} "
        f"session={bt.get('session_mode', 'any')} max_fib_dist={bt.get('max_fib_dist_atr')}\n",
        run_dir,
    )

    gold = Path(DEFAULT_GOLD)
    silver = Path(DEFAULT_SILVER)

    if do_label:
        log("STEP 1/5 label")
        feats = _read_table(silver)
        labeled = add_reversal_labels(feats, cfg)
        write_frame(labeled, gold)
        rate = float(labeled[target].mean(skipna=True)) if target in labeled.columns else float(
            labeled["y_reversal"].mean(skipna=True)
        )
        write_metrics(
            {
                "target": target,
                "y_reversal_rate": float(labeled["y_reversal"].mean(skipna=True)),
                "target_positive_rate": rate,
                "label_atr_multiple": cfg["label"].get("atr_multiple"),
                "label_approach_bars": cfg["label"].get("approach_bars"),
                "label_approach_min_atr": cfg["label"].get("approach_min_atr"),
                "n_rows": int(len(labeled)),
            },
            run_dir,
        )
        log(f"target={target} positive_rate={rate:.4f}")

    df = _read_table(gold)
    if target not in df.columns:
        raise SystemExit(f"target column missing: {target}. Re-run with label step.")

    abl_path = PROJECT_ROOT / "data" / "gold" / "ablation_results.csv"
    if do_ablation:
        log(f"STEP 2/5 ablation target={target}")
        model_dir = PROJECT_ROOT / "models"
        results = run_ablation(df, cfg, target=target, save_best_dir=model_dir)
        write_frame(results, abl_path)
        save_artifact(abl_path, run_dir=run_dir)
        a = analyze_ablation(results)
        write_metrics(
            {
                "target": target,
                "best_model": a.get("best_model"),
                "best_auc_test": None
                if not a.get("deltas")
                else max((d.get("auc") or 0) for d in a["deltas"]),
                "ablation_verdict": a.get("verdict_id"),
            },
            run_dir,
        )
        print(results.to_string(index=False))

    wf_path = PROJECT_ROOT / "data" / "gold" / "walk_forward.csv"
    if do_walk_forward:
        log(f"STEP 3/5 walk-forward target={target}")
        fams = families_wf or ["technical", "fibonacci", "cycle"]
        purge = int(cfg.get("label", {}).get("horizon_bars", 16))
        wf = walk_forward(df, families=fams, target=target, purge_bars=purge)
        write_frame(wf, wf_path)
        save_artifact(wf_path, run_dir=run_dir)
        w = analyze_walk_forward(wf)
        write_metrics(
            {
                "wf_auc_mean": w.get("auc_mean"),
                "wf_auc_std": w.get("auc_std"),
                "wf_acc_mean": w.get("acc_mean"),
                "wf_n_folds": w.get("n_folds"),
            },
            run_dir,
        )
        log(w.get("summary", ""))

    bt_trades = PROJECT_ROOT / "data" / "gold" / "backtest_trades.csv"
    bt_summary = PROJECT_ROOT / "data" / "gold" / "backtest_summary.json"
    if do_backtest:
        log("STEP 4/5 backtest")
        trades, summary = run_backtest(cfg, split=bt.get("split", "test"))
        print_backtest_report(summary, trades)
        write_frame(trades, bt_trades)
        write_json(bt_summary, summary)
        save_artifact(bt_trades, run_dir=run_dir)
        save_artifact(bt_summary, run_dir=run_dir)
        pf = summary.get("profit_factor") or 0
        dd = summary.get("max_drawdown_pct") or 100
        gate = (
            "PASS"
            if summary.get("n_trades", 0) > 0
            and pf >= cfg["gates"]["min_profit_factor_oos"]
            and dd <= cfg["gates"]["max_drawdown_pct"]
            and summary.get("return_pct", -1) > 0
            else "FAIL"
        )
        write_metrics(
            {
                "bt_n_trades": summary.get("n_trades"),
                "bt_winrate": summary.get("winrate"),
                "bt_profit_factor": summary.get("profit_factor"),
                "bt_return_pct": summary.get("return_pct"),
                "bt_max_dd_pct": summary.get("max_drawdown_pct"),
                "bt_split": summary.get("split"),
                "bt_min_probability": summary.get("min_probability"),
                "bt_cooldown_bars": summary.get("cooldown_bars"),
                "bt_side_mode": summary.get("side_mode"),
                "bt_session_mode": summary.get("session_mode"),
                "bt_max_fib_dist_atr": summary.get("max_fib_dist_atr"),
                "gate": gate,
            },
            run_dir,
        )

    log("STEP 5/5 finalize journal")
    # reload metrics for report lines
    metrics = {}
    mp = run_dir / "metrics.json"
    if mp.exists():
        metrics = json.loads(mp.read_text(encoding="utf-8"))
    lines = [
        f"label_rate={metrics.get('y_reversal_rate')}",
        f"best_model={metrics.get('best_model')} auc_test={metrics.get('best_auc_test')}",
        f"walk_forward_auc_mean={metrics.get('wf_auc_mean')}",
        f"backtest PF={metrics.get('bt_profit_factor')} return={metrics.get('bt_return_pct')}% "
        f"DD={metrics.get('bt_max_dd_pct')}%",
        f"GATE={metrics.get('gate')}",
        f"folder={run_dir}",
    ]
    finalize_run(lines, run_dir)
    log_block("RESEARCH PASS DONE", lines)
    log(f"All experiments live under: {EXPERIMENTS_ROOT}")
    return run_dir

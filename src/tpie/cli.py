"""CLI entrypoints: python -m tpie <command> ..."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from tpie.analyze import print_simple_report
from tpie.features import build_feature_matrix
from tpie.features.astro import shuffle_astro_block
from tpie.labels import add_barrier_labels, add_reversal_labels
from tpie.logging_util import log, log_block, write_json
from tpie.models import run_ablation, walk_forward
from tpie.pipeline import (
    DEFAULT_BRONZE,
    DEFAULT_CONFIG,
    DEFAULT_GOLD,
    DEFAULT_RAW,
    DEFAULT_SILVER,
    PROJECT_ROOT,
    parse_families,
    read_ohlcv,
    write_frame,
)
from tpie.realtime import run_realtime
from tpie.splits import resolve_split_bounds
from tpie.utils import load_config
from tpie.validate import validate_ohlcv


def _read_table(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    if path.suffix.lower() in {".parquet", ".pq"}:
        return pd.read_parquet(path)
    return pd.read_csv(path)


def _print_frame_summary(name: str, df: pd.DataFrame) -> None:
    dt = pd.to_datetime(df["datetime"], utc=True) if "datetime" in df.columns else None
    lines = [f"rows={len(df)}", f"cols={df.shape[1]}"]
    if dt is not None and len(dt):
        lines.append(f"range={dt.min()} -> {dt.max()}")
    if "y_reversal" in df.columns:
        y = df["y_reversal"]
        n_lab = int(y.notna().sum())
        n_nan = int(y.isna().sum())
        rate = float(y.mean(skipna=True)) if n_lab else float("nan")
        lines.append(f"y_reversal_labeled={n_lab} excluded_nan={n_nan} rate={rate:.4f}")
        if "label_ambiguous" in df.columns:
            lines.append(f"ambiguous_same_bar={int(df['label_ambiguous'].sum())}")
        if "first_hit_dir" in df.columns:
            fh = df["first_hit_dir"]
            lines.append(
                f"first_hit up={int((fh == 1).sum())} down={int((fh == -1).sum())} "
                f"neither_or_tie={int((fh == 0).sum())}"
            )
    if "y_barrier_win" in df.columns:
        yb = df["y_barrier_win"]
        n_lab = int(yb.notna().sum())
        rate = float(yb.mean(skipna=True)) if n_lab else float("nan")
        lines.append(f"y_barrier_win_labeled={n_lab} rate={rate:.4f}")
    log_block(name, lines)


def cmd_ingest(args: argparse.Namespace) -> int:
    df = read_ohlcv(args.input)
    validate_ohlcv(df, expected_years=args.expected_years)
    out = write_frame(df, args.output)
    log(f"wrote {out}")
    return 0


def cmd_fetch_dukascopy(args: argparse.Namespace) -> int:
    from tpie.dukascopy import fetch_xauusd_m15

    df = fetch_xauusd_m15(years=float(args.years), symbol=args.symbol, sleep_s=float(args.sleep))
    report = validate_ohlcv(df, expected_years=float(args.years))
    out = write_frame(df, args.output)
    write_json(
        Path(args.output).with_suffix(".meta.json"),
        {"symbol": args.symbol, "source": "dukascopy", **report},
    )
    log(f"wrote {out}")
    return 0


def cmd_fetch_mt5(args: argparse.Namespace) -> int:
    from tpie.mt5_data import fetch_m15_history, init_mt5, resolve_symbol, shutdown_mt5

    cfg = load_config(args.config)
    candidates = [args.symbol] if args.symbol else cfg.get("data_source", {}).get(
        "symbol_candidates", ["XAUUSD"]
    )
    init_mt5(args.mt5_path)
    try:
        symbol = resolve_symbol([c for c in candidates if c])
        df = fetch_m15_history(symbol, years=int(args.years))
        report = validate_ohlcv(df, expected_years=float(args.years))
        out = write_frame(df, args.output)
        write_json(Path(args.output).with_suffix(".meta.json"), {"symbol": symbol, **report})
        log(f"wrote {out}")
    finally:
        shutdown_mt5()
    return 0


def cmd_features(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    families = parse_families(args.families)
    df = read_ohlcv(args.input)
    log(f"building features | families={families}")
    feats = build_feature_matrix(df, cfg, families=families)
    out = write_frame(feats, args.output)
    _print_frame_summary("FEATURES", feats)
    log(f"wrote {out}")
    return 0


def cmd_enrich_astro(args: argparse.Namespace) -> int:
    """Append planetary features onto existing silver (skip if already present)."""
    from tpie.features.astro import add_astro_features, has_astro_columns

    cfg = load_config(args.config)
    path_in = Path(args.input)
    feats = _read_table(path_in)
    if has_astro_columns(feats) and not args.force:
        log("astro columns already present — skip compute (use --force to rebuild)")
    else:
        # drop old astro cols if forcing
        if args.force and has_astro_columns(feats):
            drop = [
                c
                for c in feats.columns
                if str(c).endswith("_deg")
                or "_angle" in str(c)
                or "_dist_" in str(c)
                or c == "mercury_retrograde"
            ]
            feats = feats.drop(columns=drop)
        log("enriching silver with astrology features (slow on full history)...")
        feats = add_astro_features(feats, cfg)
        write_frame(feats, path_in)
        log(f"updated {path_in}")

    labeled = add_reversal_labels(feats, cfg)
    labeled = add_barrier_labels(labeled, cfg)
    out = write_frame(labeled, args.output)
    _print_frame_summary("GOLD + ASTRO", labeled)
    n_astro = sum(1 for c in labeled.columns if str(c).endswith("_deg") or "_dist_" in str(c))
    log(f"astro-ish columns≈{n_astro}")
    log(f"wrote {out}")
    return 0


def cmd_label(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    feats = _read_table(args.input)
    if "atr" not in feats.columns:
        raise SystemExit("input must be feature matrix (needs atr). run: python -m tpie features")
    labeled = add_reversal_labels(feats, cfg)
    labeled = add_barrier_labels(labeled, cfg)
    out = write_frame(labeled, args.output)
    _print_frame_summary("LABELS", labeled)
    if "y_barrier_win" in labeled.columns:
        yb = labeled["y_barrier_win"]
        log(
            f"y_barrier_win labeled={int(yb.notna().sum())} "
            f"rate={float(yb.mean(skipna=True)):.4f}"
        )
    log(f"wrote {out}")
    return 0


def cmd_policy_grid(args: argparse.Namespace) -> int:
    from tpie.policy_grid import load_policy_grid_config, run_policy_grid

    cfg = load_config(args.config)
    grid = load_policy_grid_config(args.grid_config)
    results, decision, run_dir = run_policy_grid(cfg, grid, tag=args.tag)
    print(results.to_string(index=False))
    log(f"decision={decision}")
    log(f"experiment -> {run_dir}")
    return 0


def cmd_expectancy_map(args: argparse.Namespace) -> int:
    from tpie.expectancy_map import load_expectancy_config, run_expectancy_map

    cfg = load_config(args.config)
    map_cfg = load_expectancy_config(args.map_config)
    _, decision, run_dir = run_expectancy_map(
        cfg, map_cfg, tag=args.tag, relabel=not args.skip_relabel
    )
    log(f"decision eligible={decision.get('eligible_count')} best={decision.get('best')}")
    log(f"experiment -> {run_dir}")
    return 0


def cmd_barrier_proof(args: argparse.Namespace) -> int:
    from tpie.policy_grid import run_barrier_proof_pass

    cfg = load_config(args.config)
    run_dir = run_barrier_proof_pass(
        cfg, tag=args.tag, skip_ablation=args.skip_ablation
    )
    log(f"barrier proof done -> {run_dir}")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    families = parse_families(args.families)
    bounds = resolve_split_bounds(cfg)
    log_block(
        "BUILD START",
        [
            f"input={args.input}",
            f"families={families}",
            f"train_end={bounds['train_end'].date()}",
            f"valid_end={bounds['valid_end'].date()}",
            f"test_end={bounds['test_end'].date()}",
        ],
    )
    ohlcv = read_ohlcv(args.input)
    validate_ohlcv(ohlcv, expected_years=args.expected_years)
    bronze = write_frame(ohlcv, args.bronze)
    log("engineering features...")
    feats = build_feature_matrix(ohlcv, cfg, families=families)
    silver = write_frame(feats, args.silver)
    log("labeling reversals + barrier...")
    labeled = add_reversal_labels(feats, cfg)
    labeled = add_barrier_labels(labeled, cfg)
    gold = write_frame(labeled, args.output)
    _print_frame_summary("GOLD DATASET", labeled)
    log(f"bronze={bronze}")
    log(f"silver={silver}")
    log(f"gold={gold}")
    return 0


def cmd_label_grid(args: argparse.Namespace) -> int:
    from tpie.label_grid import apply_recommended_label, load_label_grid_config, run_label_grid

    cfg = load_config(args.config)
    grid_cfg = load_label_grid_config(args.grid_config)
    silver = _read_table(args.input)
    log_block(
        "LABEL GRID START",
        [
            f"input={args.input}",
            f"cells={len(grid_cfg.get('cells', []))}",
            "split=VALID only for selection | TEST locked",
            "control=Model A technical",
        ],
    )
    results, decision, run_dir = run_label_grid(
        silver, cfg, grid_cfg, tag=args.tag
    )
    print(results.to_string(index=False))
    if decision.get("winner"):
        log(f"WINNER cell={decision['winner']['cell_id']} valid_auc={decision['winner']['valid_auc']}")
        rec = run_dir / "artifacts" / "recommended_label.yaml"
        if args.apply_winner and rec.exists():
            apply_recommended_label(Path(args.config), rec)
            log(f"applied winner into {args.config} — next: python -m tpie label")
        else:
            log(f"recommended label -> {rec} (re-run with --apply-winner to write config)")
    else:
        log("NO WINNER — check constraints / results")
    log(f"experiment -> {run_dir}")
    return 0


def cmd_ablation(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    df = _read_table(args.input)
    _print_frame_summary("ABLATION INPUT", df)
    model_dir = PROJECT_ROOT / "models"
    results = run_ablation(df, cfg, target=args.target, save_best_dir=model_dir)
    out = write_frame(results, args.output)

    # Delta vs A on test
    lines = []
    if not results.empty and "split" in results.columns and "auc" in results.columns:
        test = results[results["split"] == "test"]
        base = test[test["model"] == "A"]
        base_auc = float(base.iloc[0]["auc"]) if not base.empty and pd.notna(base.iloc[0]["auc"]) else None
        for _, row in test.sort_values("model").iterrows():
            auc = row.get("auc")
            delta = None if base_auc is None or pd.isna(auc) else float(auc) - base_auc
            dtxt = "n/a" if delta is None else f"{delta:+.4f}"
            lines.append(
                f"{row['model']}: auc={auc} acc={row.get('accuracy')} "
                f"prec={row.get('precision')} delta_vs_A={dtxt} n_feat={row.get('n_features')}"
            )
    log_block("ABLATION RESULTS", lines or [results.to_string(index=False)])
    print(results.to_string(index=False))
    log(f"wrote {out}")
    # also dump summary stub for analyze
    write_json(
        PROJECT_ROOT / "data" / "gold" / "ablation_summary.json",
        {"rows": results.to_dict(orient="records")},
    )
    return 0


def cmd_walk_forward(args: argparse.Namespace) -> int:
    from tpie.models.walk_forward import summarize_walk_forward

    cfg = load_config(args.config)
    df = _read_table(args.input)
    families = parse_families(args.families)
    purge = args.purge_bars
    if purge is None:
        purge = int(cfg.get("label", {}).get("horizon_bars", 16))
    log(
        f"walk-forward | families={families} train={args.train_bars} "
        f"test={args.test_bars} purge={purge}"
    )
    wf = walk_forward(
        df,
        families=families,
        target=args.target,
        train_bars=args.train_bars,
        test_bars=args.test_bars,
        step_bars=args.step_bars,
        purge_bars=purge,
    )
    out = write_frame(wf, args.output)
    if wf.empty:
        log("walk-forward: no folds (not enough rows)")
    else:
        s = summarize_walk_forward(wf)
        log_block("WALK-FORWARD SUMMARY", [s.get("summary", "")])
        print(wf.tail().to_string(index=False))
    log(f"wrote {out}")
    return 0


def cmd_shuffle_test(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    df = _read_table(args.input)
    ladder_real = ["technical", "fibonacci", "cycle", "gann", "astrology"]
    cfg_real = {**cfg, "models": {**cfg["models"], "ladder": {"E_real": ladder_real}}}
    cfg_shuf = {**cfg, "models": {**cfg["models"], "ladder": {"E_shuffle": ladder_real}}}
    real = run_ablation(df, cfg_real, target=args.target)
    null = run_ablation(shuffle_astro_block(df, seed=args.seed), cfg_shuf, target=args.target)
    cmp = pd.concat([real, null], ignore_index=True)
    out = write_frame(cmp, args.output)
    print(cmp.to_string(index=False))
    log(f"wrote {out}")
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    print_simple_report(args.ablation, args.walk_forward)
    return 0


def cmd_realtime(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    return run_realtime(cfg, once=args.once)


def cmd_backtest(args: argparse.Namespace) -> int:
    from tpie.backtest import print_backtest_report, run_backtest
    from tpie.experiment_log import save_artifact

    cfg = load_config(args.config)
    bt = dict(cfg.get("backtest", {}))
    if args.min_probability is not None:
        bt["min_probability"] = args.min_probability
    if args.sl_atr is not None:
        bt["sl_atr"] = args.sl_atr
    if args.tp_atr is not None:
        bt["tp_atr"] = args.tp_atr
    if args.spread is not None:
        bt["spread_price"] = args.spread
    cfg = {**cfg, "backtest": bt}

    trades, summary = run_backtest(cfg, split=args.split)
    print_backtest_report(summary, trades)
    out_trades = Path(args.output)
    out_summary = out_trades.with_name("backtest_summary.json")
    write_frame(trades, out_trades)
    write_json(out_summary, summary)
    save_artifact(out_trades)
    save_artifact(out_summary)
    log(f"wrote {out_trades}")
    log(f"wrote {out_summary}")
    return 0


def cmd_research(args: argparse.Namespace) -> int:
    from tpie.research import run_research_pass

    run_research_pass(
        tag=args.tag,
        notes=args.notes or "",
        do_label=not args.skip_label,
        do_ablation=not args.skip_ablation,
        do_walk_forward=not args.skip_walk_forward,
        do_backtest=not args.skip_backtest,
        min_probability=args.min_probability,
        sl_atr=args.sl_atr,
        tp_atr=args.tp_atr,
        spread_price=args.spread,
        split=args.split,
        cooldown_bars=args.cooldown_bars,
        side_mode=args.side,
        target=args.target,
        session_mode=args.session,
        max_fib_dist_atr=args.max_fib_dist_atr,
    )
    return 0


def cmd_journal(args: argparse.Namespace) -> int:
    from tpie.experiment_log import print_journal

    print_journal(limit=args.limit)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tpie",
        description="XAUUSD Time-Price Intelligence Engine (script pipeline)",
    )
    p.add_argument("--config", default=str(DEFAULT_CONFIG), help="Path to experiment.yaml")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("fetch-dukascopy", help="Download ~10y XAUUSD M15 via Dukascopy (no MT5)")
    s.add_argument("--years", type=float, default=10.0)
    s.add_argument("--output", default=str(DEFAULT_RAW))
    s.add_argument("--symbol", default="XAUUSD")
    s.add_argument("--sleep", type=float, default=0.05)
    s.set_defaults(func=cmd_fetch_dukascopy)

    s = sub.add_parser("fetch-mt5", help="Download ~10y XAUUSD M15 from MetaTrader5 (optional)")
    s.add_argument("--years", type=float, default=10.0)
    s.add_argument("--output", default=str(DEFAULT_RAW))
    s.add_argument("--symbol", default=None)
    s.add_argument("--mt5-path", default=None)
    s.set_defaults(func=cmd_fetch_mt5)

    s = sub.add_parser("ingest", help="Normalize raw OHLCV -> bronze")
    s.add_argument("--input", default=str(DEFAULT_RAW))
    s.add_argument("--output", default=str(DEFAULT_BRONZE))
    s.add_argument("--expected-years", type=float, default=10.0)
    s.set_defaults(func=cmd_ingest)

    s = sub.add_parser("features", help="Build feature matrix -> silver")
    s.add_argument("--input", default=str(DEFAULT_BRONZE))
    s.add_argument("--output", default=str(DEFAULT_SILVER))
    s.add_argument("--families", default="technical,fibonacci,cycle,gann")
    s.set_defaults(func=cmd_features)

    s = sub.add_parser(
        "enrich-astro",
        help="Append planetary features to silver + relabel gold (keeps existing features)",
    )
    s.add_argument("--input", default=str(DEFAULT_SILVER))
    s.add_argument("--output", default=str(DEFAULT_GOLD))
    s.add_argument("--force", action="store_true", help="recompute even if astro cols exist")
    s.set_defaults(func=cmd_enrich_astro)

    s = sub.add_parser("label", help="Attach reversal labels -> gold")
    s.add_argument("--input", default=str(DEFAULT_SILVER))
    s.add_argument("--output", default=str(DEFAULT_GOLD))
    s.set_defaults(func=cmd_label)

    s = sub.add_parser(
        "label-grid",
        help="Grid horizon×ATR on VALID only (Model A control; TEST locked)",
    )
    s.add_argument("--input", default=str(DEFAULT_SILVER))
    s.add_argument("--grid-config", default=str(PROJECT_ROOT / "config" / "label_grid.yaml"))
    s.add_argument("--tag", default="label_grid_v1")
    s.add_argument(
        "--apply-winner",
        action="store_true",
        help="write winning label into experiment.yaml (optional; do after review)",
    )
    s.set_defaults(func=cmd_label_grid)

    s = sub.add_parser(
        "policy-grid",
        help="VALID-only trading policy grid (PF/DD); TEST locked",
    )
    s.add_argument("--grid-config", default=str(PROJECT_ROOT / "config" / "policy_grid.yaml"))
    s.add_argument("--tag", default="policy_grid_v1")
    s.set_defaults(func=cmd_policy_grid)

    s = sub.add_parser(
        "barrier-proof",
        help="Barrier labels + ablation on y_barrier_win + VALID policy grid",
    )
    s.add_argument("--tag", default="barrier_proof_v1")
    s.add_argument("--skip-ablation", action="store_true")
    s.set_defaults(func=cmd_barrier_proof)

    s = sub.add_parser(
        "expectancy-map",
        help="VALID regime expectancy fade|trend (no ML); find positive pockets",
    )
    s.add_argument("--map-config", default=str(PROJECT_ROOT / "config" / "expectancy_map.yaml"))
    s.add_argument("--tag", default="expectancy_map_v1")
    s.add_argument("--skip-relabel", action="store_true")
    s.set_defaults(func=cmd_expectancy_map)

    s = sub.add_parser("build", help="ingest + features + labels")
    s.add_argument("--input", default=str(DEFAULT_RAW))
    s.add_argument("--bronze", default=str(DEFAULT_BRONZE))
    s.add_argument("--silver", default=str(DEFAULT_SILVER))
    s.add_argument("--output", default=str(DEFAULT_GOLD))
    s.add_argument("--families", default="technical,fibonacci,cycle,gann")
    s.add_argument("--expected-years", type=float, default=10.0)
    s.set_defaults(func=cmd_build)

    s = sub.add_parser("ablation", help="Train/eval models A-E + save best model")
    s.add_argument("--input", default=str(DEFAULT_GOLD))
    s.add_argument("--output", default=str(PROJECT_ROOT / "data" / "gold" / "ablation_results.csv"))
    s.add_argument("--target", default="y_reversal")
    s.set_defaults(func=cmd_ablation)

    s = sub.add_parser("walk-forward", help="Walk-forward evaluation")
    s.add_argument("--input", default=str(DEFAULT_GOLD))
    s.add_argument("--output", default=str(PROJECT_ROOT / "data" / "gold" / "walk_forward.csv"))
    s.add_argument("--families", default="technical,fibonacci,cycle")
    s.add_argument("--target", default="y_reversal")
    s.add_argument("--train-bars", type=int, default=15000)
    s.add_argument("--test-bars", type=int, default=2000)
    s.add_argument("--step-bars", type=int, default=2000)
    s.add_argument(
        "--purge-bars",
        type=int,
        default=None,
        help="gap between train and test (default=label horizon_bars)",
    )
    s.set_defaults(func=cmd_walk_forward)

    s = sub.add_parser("shuffle-test", help="Astrology shuffle null test")
    s.add_argument("--input", default=str(DEFAULT_GOLD))
    s.add_argument("--output", default=str(PROJECT_ROOT / "data" / "gold" / "shuffle_test.csv"))
    s.add_argument("--target", default="y_reversal")
    s.add_argument("--seed", type=int, default=42)
    s.set_defaults(func=cmd_shuffle_test)

    s = sub.add_parser("analyze", help="Plain-language summary of ablation/walk-forward")
    s.add_argument("--ablation", default=str(PROJECT_ROOT / "data" / "gold" / "ablation_results.csv"))
    s.add_argument("--walk-forward", default=str(PROJECT_ROOT / "data" / "gold" / "walk_forward.csv"))
    s.set_defaults(func=cmd_analyze)

    s = sub.add_parser("realtime", help="MT5 observe-only monitor with CMD logs")
    s.add_argument("--once", action="store_true")
    s.set_defaults(func=cmd_realtime)

    s = sub.add_parser("backtest", help="Trading sim from saved model (SL/TP + spread)")
    s.add_argument("--input", default=str(DEFAULT_GOLD), help="unused; reads gold dataset")
    s.add_argument("--split", default="test", choices=["train", "valid", "test"])
    s.add_argument("--min-probability", type=float, default=None)
    s.add_argument("--sl-atr", type=float, default=None)
    s.add_argument("--tp-atr", type=float, default=None)
    s.add_argument("--spread", type=float, default=None, help="round-trip spread in price")
    s.add_argument("--output", default=str(PROJECT_ROOT / "data" / "gold" / "backtest_trades.csv"))
    s.set_defaults(func=cmd_backtest)

    s = sub.add_parser("research", help="Full pass + experiment journal (recommended)")
    s.add_argument("--tag", required=True, help="short name e.g. tight_label_1p5atr")
    s.add_argument("--notes", default="", help="hypothesis / what changed this run")
    s.add_argument("--skip-label", action="store_true")
    s.add_argument("--skip-ablation", action="store_true")
    s.add_argument("--skip-walk-forward", action="store_true")
    s.add_argument("--skip-backtest", action="store_true")
    s.add_argument("--min-probability", type=float, default=None, help="override backtest.min_probability")
    s.add_argument("--sl-atr", type=float, default=None)
    s.add_argument("--tp-atr", type=float, default=None)
    s.add_argument("--spread", type=float, default=None)
    s.add_argument("--split", default=None, choices=["train", "valid", "test"])
    s.add_argument("--cooldown-bars", type=int, default=None, help="bars to skip after each exit")
    s.add_argument(
        "--side",
        default=None,
        choices=["fade", "short", "long", "short_any", "long_any"],
        help="fade=approach fade; short/long=fade filtered; *_any=directional model",
    )
    s.add_argument(
        "--target",
        default="y_reversal",
        help="label column for ablation/WF e.g. y_reversal | y_rev_down | y_rev_up",
    )
    s.add_argument(
        "--session",
        default=None,
        choices=["any", "overlap", "london_ny", "london", "newyork"],
        help="confluence: only trade in these sessions",
    )
    s.add_argument(
        "--max-fib-dist-atr",
        type=float,
        default=None,
        help="confluence: require nearest fib within this ATR distance",
    )
    s.set_defaults(func=cmd_research)

    s = sub.add_parser("journal", help="Show experiment trial-and-error history")
    s.add_argument("--limit", type=int, default=15)
    s.set_defaults(func=cmd_journal)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())

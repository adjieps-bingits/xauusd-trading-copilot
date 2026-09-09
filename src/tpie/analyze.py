"""Simple plain-language analysis of ablation / walk-forward / backtest results."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from tpie.experiment_log import list_runs
from tpie.logging_util import log_block, write_json
from tpie.pipeline import PROJECT_ROOT


def _pct(x: float | None) -> str:
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return "n/a"
    return f"{100 * float(x):.2f}%"


def analyze_ablation(results: pd.DataFrame) -> dict:
    if results.empty:
        return {"ok": False, "summary": "Tidak ada hasil ablation."}
    if "error" in results.columns and results["error"].notna().all():
        return {"ok": False, "summary": "Semua model error.", "errors": results.to_dict(orient="records")}

    clean = results.dropna(subset=["split"]) if "split" in results.columns else results
    test = clean[clean["split"] == "test"].copy() if "split" in clean.columns else clean
    valid = clean[clean["split"] == "valid"].copy() if "split" in clean.columns else clean

    lines = []
    deltas = []
    baseline_auc = None
    if not test.empty and "auc" in test.columns:
        base = test[test["model"] == "A"]
        if not base.empty:
            baseline_auc = float(base.iloc[0]["auc"])
        for _, row in test.sort_values("model").iterrows():
            auc = row.get("auc")
            delta = None if baseline_auc is None or pd.isna(auc) else float(auc) - baseline_auc
            deltas.append(
                {
                    "model": row["model"],
                    "auc": None if pd.isna(auc) else float(auc),
                    "accuracy": float(row.get("accuracy", float("nan"))),
                    "precision": float(row.get("precision", float("nan"))),
                    "delta_auc_vs_A": delta,
                    "n_features": int(row.get("n_features", 0)),
                }
            )
            dtxt = "n/a" if delta is None else f"{delta:+.4f}"
            lines.append(
                f"Model {row['model']}: AUC={auc:.4f}  Acc={_pct(row.get('accuracy'))}  "
                f"Prec={_pct(row.get('precision'))}  delta_vs_A={dtxt}"
            )

    best = None
    best_valid = None
    if deltas:
        best = max(deltas, key=lambda d: d["auc"] if d["auc"] is not None else -1)
    if not valid.empty and "auc" in valid.columns:
        vclean = valid.dropna(subset=["auc"])
        if not vclean.empty:
            row = vclean.sort_values("auc", ascending=False).iloc[0]
            best_valid = {"model": row["model"], "auc": float(row["auc"])}

    overfit_notes = []
    if not test.empty and not valid.empty and "auc" in test.columns:
        for model in sorted(set(test["model"]) & set(valid["model"])):
            va = valid[valid["model"] == model]["auc"]
            te = test[test["model"] == model]["auc"]
            if va.empty or te.empty or pd.isna(va.iloc[0]) or pd.isna(te.iloc[0]):
                continue
            gap = float(va.iloc[0]) - float(te.iloc[0])
            if gap > 0.03:
                overfit_notes.append(
                    f"Model {model}: valid AUC lebih tinggi {gap:.3f} dari test -> waspada overfit."
                )

    verdict_parts = []
    if best_valid:
        verdict_parts.append(
            f"Model dikunci dari VALID: {best_valid['model']} (AUC {best_valid['auc']:.4f})."
        )
    if best and best["auc"] is not None:
        verdict_parts.append(f"Report-only TEST terbaik: {best['model']} (AUC {best['auc']:.4f}).")
        if best["model"] == "A" or (best.get("delta_auc_vs_A") is not None and best["delta_auc_vs_A"] < 0.005):
            verdict_parts.append(
                "Fib/Cycle/Gann belum jelas nambah edge berarti vs technical saja."
            )
        elif best["model"] in {"B", "C", "D", "E"}:
            verdict_parts.append(
                f"Family tambahan sampai {best['model']} terlihat membantu di test set (report-only)."
            )
    if overfit_notes:
        verdict_parts.append("Ada tanda overfit — cek detail.")
    else:
        verdict_parts.append("Tidak ada gap valid>>test yang mencolok.")

    return {
        "ok": True,
        "best_model": None if not best_valid else best_valid["model"],
        "best_model_test_report_only": None if not best else best["model"],
        "lines": lines,
        "deltas": deltas,
        "overfit_notes": overfit_notes,
        "verdict_id": " ".join(verdict_parts),
        "verdict_en": " ".join(verdict_parts),
    }


def analyze_walk_forward(wf: pd.DataFrame) -> dict:
    from tpie.models.walk_forward import summarize_walk_forward

    return summarize_walk_forward(wf)


def analyze_backtest(summary: dict) -> dict:
    if not summary or summary.get("n_trades", 0) == 0:
        return {"ok": False, "summary": "Backtest kosong / belum dijalankan."}
    pf = summary.get("profit_factor")
    lines = [
        f"trades={summary.get('n_trades')}",
        f"winrate={_pct(summary.get('winrate'))}",
        f"profit_factor={pf:.3f}" if isinstance(pf, (int, float)) else "profit_factor=n/a",
        f"return={summary.get('return_pct'):+.2f}%" if summary.get("return_pct") is not None else "return=n/a",
        f"max_DD={summary.get('max_drawdown_pct'):.2f}%"
        if summary.get("max_drawdown_pct") is not None
        else "max_DD=n/a",
    ]
    gate = "FAIL"
    if (
        isinstance(pf, (int, float))
        and pf >= 1.15
        and (summary.get("max_drawdown_pct") or 100) <= 25
        and (summary.get("return_pct") or -1) > 0
    ):
        gate = "PASS"
    lines.append(f"GATE={gate}")
    return {"ok": True, "lines": lines, "gate": gate, "summary": "; ".join(lines)}


def _compare_to_previous_runs(lines: list[str]) -> None:
    hist = list_runs(limit=5)
    if len(hist) < 1:
        lines.append("--- JOURNAL ---")
        lines.append("Belum ada history di experiments/index.csv (jalankan: python -m tpie research)")
        return
    lines.append("--- JOURNAL (trial & error) ---")
    cols = [
        c
        for c in [
            "run_id",
            "y_reversal_rate",
            "best_auc_test",
            "bt_profit_factor",
            "bt_return_pct",
            "gate",
        ]
        if c in hist.columns
    ]
    lines.append(hist[cols].tail(5).to_string(index=False))
    if len(hist) >= 2:
        prev = hist.iloc[-2]
        cur = hist.iloc[-1]
        for key, label in [
            ("best_auc_test", "AUC test"),
            ("bt_profit_factor", "PF"),
            ("bt_return_pct", "Return%"),
        ]:
            if key in hist.columns and pd.notna(prev.get(key)) and pd.notna(cur.get(key)):
                delta = float(cur[key]) - float(prev[key])
                lines.append(f"delta vs previous run ({label}): {delta:+.4f}")


def print_simple_report(
    ablation_path: str | Path | None = None,
    wf_path: str | Path | None = None,
    backtest_path: str | Path | None = None,
) -> dict:
    ablation_path = Path(ablation_path or PROJECT_ROOT / "data" / "gold" / "ablation_results.csv")
    wf_path = Path(wf_path or PROJECT_ROOT / "data" / "gold" / "walk_forward.csv")
    backtest_path = Path(backtest_path or PROJECT_ROOT / "data" / "gold" / "backtest_summary.json")
    payload: dict = {}
    lines: list[str] = []

    if ablation_path.exists():
        abl = pd.read_csv(ablation_path)
        a = analyze_ablation(abl)
        payload["ablation"] = a
        lines.append("--- ABLATION ---")
        lines.extend(a.get("lines") or [a.get("summary", "")])
        for n in a.get("overfit_notes") or []:
            lines.append(n)
        lines.append(f"VERDICT: {a.get('verdict_id', a.get('summary'))}")
    else:
        lines.append(f"Ablation file missing: {ablation_path}")

    if wf_path.exists():
        wf = pd.read_csv(wf_path)
        w = analyze_walk_forward(wf)
        payload["walk_forward"] = w
        lines.append("--- WALK-FORWARD ---")
        lines.append(w.get("summary", ""))
    else:
        lines.append(f"Walk-forward file missing: {wf_path}")

    if backtest_path.exists():
        summary = json.loads(backtest_path.read_text(encoding="utf-8"))
        b = analyze_backtest(summary)
        payload["backtest"] = b
        lines.append("--- BACKTEST ---")
        lines.extend(b.get("lines") or [b.get("summary", "")])
    else:
        lines.append("Backtest summary missing (run: python -m tpie backtest)")

    _compare_to_previous_runs(lines)
    lines.append(
        "Catatan: AUC bagus belum tentu profit. GATE backtest yang menentukan sebelum duit."
    )
    log_block("ANALISIS SEDERHANA", lines)
    out = write_json(PROJECT_ROOT / "data" / "gold" / "summary.json", payload)
    print(f"wrote {out}")
    return payload

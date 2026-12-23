"""Trading Lab persona replay runner with Weapon-Based Execution Policy, Intent, and M1 Lifecycle.

Pipeline per sinyal:
SIGNAL (at cursor bar i)
  -> TRADE INTENT & EXECUTION POLICY
       - NEXT_BAR_MARKET (e.g. HANDGUN / reaction capture):
           Fills immediately on open of bar i+1 with spread cost.
       - PATIENT_LIMIT (e.g. SNIPER / trend capture):
           Waits in PENDING state; fills if limit touched within expiry window.
           Cancels if SL breached before fill.
  -> M1 LIFECYCLE VALIDATION (Phase 1.5 - HANDGUN):
       - Evaluates dynamic 3-10 bar M1 micro-structure after fill.
       - LEVEL 0 (CONFIRMED): Bullish/bearish follow-through -> Hold to target.
       - LEVEL 1 (WEAK): Sluggish movement -> Monitor.
       - LEVEL 2 (DEGRADED): Micro structure failing -> Tighten SL.
       - LEVEL 3 (FAILED): Opposite impulse -> EARLY EXIT (cuts loss early).
  -> ACTIVE POSITION
       - HANDGUN -> SCALP exit model (full exit @ TP1, short holding).
       - SNIPER  -> RUNNER exit model (partial bank @ 1R, move SL to BE, trail runner).
  -> RESULTS
       - CLOSED (TP / SL / BE / EARLY_EXIT) with Gross R, Net R, Net USD, Total Cost.
       - UNRESOLVED (still OPEN at horizon; separated from realized PnL).
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd

from strategies.personas import get_persona
from strategies.personas.franz_config import DEFAULT_FRANZ_CONFIG
from strategies.personas.franz_lifecycle import validate_m1_reaction
from strategies.personas.franz_report import build_report
from xaucopilot.agent.costs import DEFAULT_SPREAD_USD, compute_results, fill_prices
from xaucopilot.lab.replay import _load

DEFAULT_LOT = 0.01


def run_replay(
    strategy: str,
    symbol: str = "XAUUSD",
    start_date: str | pd.Timestamp | None = None,
    end_date: str | pd.Timestamp | None = None,
    horizon_bars: int | None = None,
    lot: float = DEFAULT_LOT,
    spread_usd: float = DEFAULT_SPREAD_USD,
) -> dict[str, Any]:
    """Replay `strategy` over [start_date, end_date] on the M5 lab tape."""
    if start_date is None or end_date is None:
        raise ValueError("start_date and end_date are required")
    persona = get_persona(strategy)

    m5 = _load("M5")
    start = pd.Timestamp(start_date)
    end = pd.Timestamp(end_date)
    mask = (m5["datetime"] >= start) & (m5["datetime"] <= end)
    idxs = m5.index[mask].to_numpy()
    if len(idxs) == 0:
        return {
            "persona": strategy,
            "symbol": symbol,
            "trades": pd.DataFrame(),
            "summary": build_report(pd.DataFrame()),
        }

    times = m5["datetime"].to_numpy()
    open_p = m5["open"].to_numpy(dtype=float)
    high = m5["high"].to_numpy(dtype=float)
    low = m5["low"].to_numpy(dtype=float)
    close = m5["close"].to_numpy(dtype=float)
    n_bars = len(m5)

    rows: list[dict[str, Any]] = []
    busy_until = -1

    for i in idxs:
        i = int(i)
        if i <= busy_until:
            continue

        cursor = pd.Timestamp(times[i])
        dec = persona.decide(cursor)
        if dec.get("action") != "EXECUTE":
            continue

        side = dec.get("side")
        intended_entry = dec.get("entry")
        sl = dec.get("sl")
        tp = dec.get("tp")
        if side not in ("BUY", "SELL") or intended_entry is None or sl is None or tp is None:
            continue

        intended_entry = float(intended_entry)
        sl = float(sl)
        tp = float(tp)
        risk = abs(intended_entry - sl)
        if risk <= 0:
            continue

        weapon = dec.get("weapon") or "N/A"
        trade_intent = dec.get("trade_intent") or "N/A"
        execution_policy = dec.get("execution_policy") or "PATIENT_LIMIT"
        exit_model = dec.get("exit_model") or "SCALP"
        expiry_bars = int(dec.get("expiry_pending_bars") or 12)
        max_holding = int(dec.get("max_holding_bars") or (horizon_bars if horizon_bars is not None else 96))
        partial_exit_r = dec.get("partial_exit_r")
        partial_fraction = float(dec.get("partial_close_fraction") or 0.5)
        move_be_after_partial = bool(dec.get("move_be_after_partial", False))

        is_filled = False
        fill_idx = -1
        fill_price = intended_entry
        fill_time = None
        current_sl = sl
        current_tp = tp

        # -------------------------------------------------------------
        # 1. EXECUTION POLICY LAYER: Market vs Patient Limit
        # -------------------------------------------------------------
        if execution_policy == "NEXT_BAR_MARKET":
            # Handgun: aggressive reaction capture on next bar open
            if i + 1 < n_bars:
                fill_idx = i + 1
                fill_time = pd.Timestamp(times[fill_idx])
                spread_calc = fill_prices(side, open_p[fill_idx], spread_usd)
                fill_price = float(spread_calc["entry_fill"])
                is_filled = True

                # Recalculate realistic risk and target from actual fill price
                risk = max(abs(fill_price - sl), 0.50)
                intended_rr = max(abs(tp - intended_entry) / max(abs(intended_entry - sl), 0.01), 1.0)
                if side == "BUY":
                    current_tp = round(fill_price + intended_rr * risk, 2)
                else:
                    current_tp = round(fill_price - intended_rr * risk, 2)
        else:
            # Sniper / Patient limit: wait in pending queue for discount touch
            pending_end_idx = min(i + 1 + expiry_bars, n_bars)
            for j in range(i + 1, pending_end_idx):
                bar_lo, bar_hi = low[j], high[j]

                if side == "BUY":
                    if bar_lo <= sl:
                        rows.append(
                            _build_unfilled_record(
                                cursor=cursor,
                                times=times,
                                idx_signal=i,
                                idx_cancel=j,
                                side=side,
                                intended_entry=intended_entry,
                                sl=sl,
                                tp=tp,
                                risk=risk,
                                lot=lot,
                                status="CANCELLED",
                                result="CANCELLED",
                                reason="SL breached before limit touched",
                                dec=dec,
                            )
                        )
                        busy_until = j
                        break

                    if bar_lo <= intended_entry:
                        is_filled = True
                        fill_idx = j
                        fill_time = pd.Timestamp(times[j])
                        spread_calc = fill_prices("BUY", intended_entry, spread_usd)
                        fill_price = float(spread_calc["entry_fill"])
                        break
                else:  # SELL
                    if bar_hi >= sl:
                        rows.append(
                            _build_unfilled_record(
                                cursor=cursor,
                                times=times,
                                idx_signal=i,
                                idx_cancel=j,
                                side=side,
                                intended_entry=intended_entry,
                                sl=sl,
                                tp=tp,
                                risk=risk,
                                lot=lot,
                                status="CANCELLED",
                                result="CANCELLED",
                                reason="SL breached before limit touched",
                                dec=dec,
                            )
                        )
                        busy_until = j
                        break

                    if bar_hi >= intended_entry:
                        is_filled = True
                        fill_idx = j
                        fill_time = pd.Timestamp(times[j])
                        spread_calc = fill_prices("SELL", intended_entry, spread_usd)
                        fill_price = float(spread_calc["entry_fill"])
                        break

            if not is_filled and busy_until < pending_end_idx - 1:
                rows.append(
                    _build_unfilled_record(
                        cursor=cursor,
                        times=times,
                        idx_signal=i,
                        idx_cancel=pending_end_idx - 1,
                        side=side,
                        intended_entry=intended_entry,
                        sl=sl,
                        tp=tp,
                        risk=risk,
                        lot=lot,
                        status="EXPIRED",
                        result="CANCELLED",
                        reason=f"Limit untouched within {expiry_bars} bars",
                        dec=dec,
                    )
                )
                busy_until = pending_end_idx - 1

        if not is_filled:
            continue

        # -------------------------------------------------------------
        # 1.5 M1 LIFECYCLE VALIDATION (Phase 1.5 - HANDGUN Reaction Check)
        # -------------------------------------------------------------
        m1_reaction_status = "N/A"
        m1_exit_triggered = False
        m1_exit_price = None

        if weapon == "HANDGUN" and fill_time is not None:
            try:
                m1_df = _load("M1")
                idx_m1 = int(m1_df["datetime"].searchsorted(fill_time, side="left"))
                m1_slice = m1_df.iloc[idx_m1 : min(idx_m1 + 15, len(m1_df))].copy()
                handgun_cfg = getattr(persona, "config", DEFAULT_FRANZ_CONFIG).handgun if hasattr(persona, "config") else None
                lifecycle_res = validate_m1_reaction(
                    m1_slice=m1_slice,
                    side=side,
                    fill_price=fill_price,
                    sl_price=current_sl,
                    config=handgun_cfg,
                )
                m1_reaction_status = lifecycle_res["status"]
                if lifecycle_res["action"] == "EARLY_EXIT" and lifecycle_res["exit_price"] is not None:
                    m1_exit_triggered = True
                    m1_exit_price = float(lifecycle_res["exit_price"])
                elif lifecycle_res["action"] == "TIGHTEN" and lifecycle_res["new_sl"] is not None:
                    current_sl = float(lifecycle_res["new_sl"])
            except Exception:
                m1_reaction_status = "M1_UNAVAILABLE"

        # -------------------------------------------------------------
        # 2. ACTIVE POSITION: Exit Model Execution
        # -------------------------------------------------------------
        active_end_idx = min(fill_idx + 1 + max_holding, n_bars)
        status = "UNRESOLVED"
        result = "OPEN"
        exit_idx = active_end_idx - 1
        exit_price = float(close[exit_idx])
        partial_banked_r = 0.0
        partial_done = False
        remaining_lot = lot
        mfe = mae = 0.0

        if m1_exit_triggered and m1_exit_price is not None:
            # Early exit triggered by failed M1 reaction
            status = "EARLY_EXIT"
            exit_idx = min(fill_idx + 1, n_bars - 1)
            exit_price = m1_exit_price
            result = "LOSS" if ((side == "BUY" and exit_price < fill_price) or (side == "SELL" and exit_price > fill_price)) else "WIN"
        else:
            for k in range(fill_idx, active_end_idx):
                bar_hi, bar_lo = high[k], low[k]

                if side == "BUY":
                    fav = bar_hi - fill_price
                    adv = fill_price - bar_lo
                    sl_hit = bar_lo <= current_sl
                    tp_hit = bar_hi >= current_tp

                    if (
                        exit_model == "RUNNER"
                        and partial_exit_r is not None
                        and not partial_done
                        and not sl_hit
                    ):
                        target_partial_px = fill_price + float(partial_exit_r) * risk
                        if bar_hi >= target_partial_px:
                            partial_done = True
                            partial_banked_r = float(partial_exit_r) * partial_fraction
                            remaining_lot = lot * (1.0 - partial_fraction)
                            if move_be_after_partial:
                                current_sl = fill_price
                else:  # SELL
                    fav = fill_price - bar_lo
                    adv = bar_hi - fill_price
                    sl_hit = bar_hi >= current_sl
                    tp_hit = bar_lo <= current_tp

                    if (
                        exit_model == "RUNNER"
                        and partial_exit_r is not None
                        and not partial_done
                        and not sl_hit
                    ):
                        target_partial_px = fill_price - float(partial_exit_r) * risk
                        if bar_lo <= target_partial_px:
                            partial_done = True
                            partial_banked_r = float(partial_exit_r) * partial_fraction
                            remaining_lot = lot * (1.0 - partial_fraction)
                            if move_be_after_partial:
                                current_sl = fill_price

                mfe = max(mfe, fav)
                mae = max(mae, adv)

                # Same-bar resolution: conservative SL first
                if sl_hit and tp_hit:
                    status = "BE" if (partial_done and current_sl == fill_price) else "SL"
                    result = "WIN" if (partial_done and partial_banked_r > 0) else "LOSS"
                    exit_idx = k
                    exit_price = current_sl
                    break
                if sl_hit:
                    status = "BE" if (partial_done and current_sl == fill_price) else "SL"
                    result = "WIN" if (partial_done and partial_banked_r > 0) else "LOSS"
                    exit_idx = k
                    exit_price = current_sl
                    break
                if tp_hit:
                    status = "TP"
                    result = "WIN"
                    exit_idx = k
                    exit_price = current_tp
                    break

        busy_until = exit_idx

        # Calculate final net of cost
        spread_exit_calc = fill_prices(
            "SELL" if side == "BUY" else "BUY", exit_price, spread_usd
        )
        effective_exit_price = float(spread_exit_calc["entry_fill"])

        cost_res = compute_results(
            side=side,
            entry=fill_price,
            exit_price=effective_exit_price,
            risk_points=risk,
            spread_entry=spread_usd / 2.0,
            spread_exit=spread_usd / 2.0,
            lot=remaining_lot,
        )

        gross_r = round(float(cost_res["result_gross_r"]) + partial_banked_r, 3)
        net_r = round(float(cost_res["result_net_r"]) + partial_banked_r, 3)
        gross_usd = round(float(cost_res["result_gross_usd"]), 2)
        net_usd = round(float(cost_res["result_net_usd"]), 2)
        cost_usd = round(float(cost_res["cost_usd_total"]), 2)

        rows.append(
            {
                "datetime": cursor,
                "entry_datetime": fill_time,
                "exit_datetime": pd.Timestamp(times[exit_idx]),
                "is_filled": True,
                "side": side,
                "intended_entry": intended_entry,
                "entry": round(fill_price, 2),
                "sl": round(current_sl, 2),
                "tp": round(current_tp, 2),
                "status": status,
                "result": result,
                "exit_price": round(effective_exit_price, 2),
                "bars_pending": int(fill_idx - i),
                "bars_holding": int(exit_idx - fill_idx),
                "bars": int(exit_idx - i),
                "risk_points": round(risk, 2),
                "r_multiple": net_r,
                "gross_r": gross_r,
                "net_r": net_r,
                "mfe_r": round(mfe / risk, 3),
                "mae_r": round(mae / risk, 3),
                "lot": lot,
                "gross_usd": gross_usd,
                "net_usd": net_usd,
                "usd": net_usd,
                "cost_usd": cost_usd,
                "partial_done": partial_done,
                "trade_intent": trade_intent,
                "execution_policy": execution_policy,
                "exit_model": exit_model,
                "m1_reaction_status": m1_reaction_status,
                "confidence_score": dec.get("confidence_score"),
                "market_regime": dec.get("market_regime"),
                "weapon": weapon,
                "strategy": dec.get("strategy"),
                "strategy_version": dec.get("strategy_version", "v1.0"),
                "config_version": dec.get("config_version", "v1.0"),
                "execution_model_version": dec.get("execution_model_version", "CAUSAL_FILL_v1.0"),
                "risk_version": dec.get("risk_version", "RISK_v1.0"),
                "capital_version": dec.get("capital_version", "CAPITAL_v1.0"),
                "dataset_version": dec.get("dataset_version", "v1.0"),
                "reasoning": " | ".join(dec.get("reasoning") or []),
                "layers_json": json.dumps(dec.get("layers"), default=str, ensure_ascii=False),
            }
        )

    trades = pd.DataFrame(rows)
    summary = build_report(trades)
    return {
        "persona": strategy,
        "symbol": symbol,
        "trades": trades,
        "summary": summary,
    }


def _build_unfilled_record(
    *,
    cursor: pd.Timestamp,
    times: np.ndarray,
    idx_signal: int,
    idx_cancel: int,
    side: str,
    intended_entry: float,
    sl: float,
    tp: float,
    risk: float,
    lot: float,
    status: str,
    result: str,
    reason: str,
    dec: dict[str, Any],
) -> dict[str, Any]:
    """Record an order that expired or was cancelled before fill."""
    return {
        "datetime": cursor,
        "entry_datetime": None,
        "exit_datetime": pd.Timestamp(times[idx_cancel]),
        "is_filled": False,
        "side": side,
        "intended_entry": intended_entry,
        "entry": intended_entry,
        "sl": sl,
        "tp": tp,
        "status": status,
        "result": result,
        "exit_price": None,
        "bars_pending": int(idx_cancel - idx_signal),
        "bars_holding": 0,
        "bars": int(idx_cancel - idx_signal),
        "risk_points": round(risk, 2),
        "r_multiple": 0.0,
        "gross_r": 0.0,
        "net_r": 0.0,
        "mfe_r": 0.0,
        "mae_r": 0.0,
        "lot": lot,
        "gross_usd": 0.0,
        "net_usd": 0.0,
        "usd": 0.0,
        "cost_usd": 0.0,
        "partial_done": False,
        "trade_intent": dec.get("trade_intent", "N/A"),
        "execution_policy": dec.get("execution_policy", "PATIENT_LIMIT"),
        "exit_model": dec.get("exit_model", "SCALP"),
        "m1_reaction_status": "N/A",
        "confidence_score": dec.get("confidence_score"),
        "market_regime": dec.get("market_regime"),
        "weapon": dec.get("weapon"),
        "strategy": dec.get("strategy"),
        "strategy_version": dec.get("strategy_version", "v1.0"),
        "config_version": dec.get("config_version", "v1.0"),
        "execution_model_version": dec.get("execution_model_version", "CAUSAL_FILL_v1.0"),
        "risk_version": dec.get("risk_version", "RISK_v1.0"),
        "capital_version": dec.get("capital_version", "CAPITAL_v1.0"),
        "dataset_version": dec.get("dataset_version", "v1.0"),
        "reasoning": reason,
        "layers_json": json.dumps(dec.get("layers"), default=str, ensure_ascii=False),
    }

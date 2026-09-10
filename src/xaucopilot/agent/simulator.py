"""Phase A — paper Execution Simulator (no MT5 orders)."""

from __future__ import annotations

from typing import Any

from xaucopilot.agent import log_store
from xaucopilot.db.repo import connect, get_meta, init_db, set_meta


DEFAULT_LOT = 0.01
DEFAULT_BALANCE = 100.0


def _price(dec: dict) -> float | None:
    p = dec.get("price")
    return float(p) if p is not None else None


def _intended_sl(dec: dict, side: str) -> float | None:
    zone = dec.get("zone") or {}
    inv = zone.get("invalid")
    if inv is not None:
        return float(inv)
    # fallback: never open without SL
    return None


def format_agent_desk(report: dict[str, Any]) -> str:
    pos = report.get("position") or {}
    intent = report.get("intent") or {}
    lines = [
        "=================================================",
        "EXECUTION AGENT v1 — SIMULATOR",
        f"Time: {report.get('ts_wib')}",
        f"Account: {report.get('account_mode', 'simulator').upper()}",
        "",
        f"POSITION: {report.get('position_label', 'FLAT')}",
        f"STATE: {report.get('state')}",
        "",
        f"Decision ACTION: {report.get('action')}",
        f"Setup score: {report.get('setup_score')}/100",
        f"Price: {report.get('price')}",
        "",
    ]
    if intent:
        lines += [
            "IF EXECUTE / LAST INTENT:",
            f"  Side: {intent.get('side')}",
            f"  Entry: {intent.get('entry')}",
            f"  SL: {intent.get('sl')}",
            f"  Lot: {intent.get('lot')}",
            f"  Reason: {intent.get('reason')}",
            "",
        ]
    if pos.get("id"):
        lines += [
            f"Open trade id: {pos.get('id')}",
            f"  Entry {pos.get('entry_price')}  SL {pos.get('sl_price')}",
            f"  MFE_R {pos.get('mfe_r')}  MAE_R {pos.get('mae_r')}",
            "",
        ]
    for m in report.get("messages") or []:
        lines.append(f"- {m}")
    lines += [
        "",
        f"Violations session: {report.get('violations', 0)}",
        f"Closed PnL R (cum): {report.get('cum_r')}",
        "=================================================",
    ]
    return "\n".join(lines)


def agent_step(payload: dict[str, Any], *, enabled: bool = True, lot: float = DEFAULT_LOT) -> dict[str, Any]:
    """
    One simulator cycle from a live decision payload.
    Never sends broker orders. Logs everything for evaluation.
    """
    init_db()
    dec = payload.get("decision") or {}
    mem = payload.get("memory") or {}
    symbol = payload.get("symbol") or "XAUUSD"
    ts_wib = payload.get("ts_wib")
    action = dec.get("action")
    score = dec.get("setup_score")
    price = _price(dec)
    messages: list[str] = []
    intent: dict[str, Any] = {}
    state = "WATCH"
    account_mode = "simulator"

    # Always log decision cycle for eval timeline
    log_store.log_event(
        "DECISION",
        symbol=symbol,
        price=price,
        action=action,
        setup_score=score,
        position_status="?",
        message=f"cycle action={action} score={score}",
        payload={
            "decision": dec,
            "memory_warnings": mem.get("warnings"),
            "ts_wib": ts_wib,
            "force_protect_wait": mem.get("force_protect_wait"),
        },
    )

    open_t = log_store.get_open_trade()
    if open_t:
        state = "HOLD"
        tid = int(open_t["id"])
        if price is not None:
            log_store.touch_excursions(tid, price)
            open_t = log_store.get_open_trade() or open_t

            # SL hit
            sl = float(open_t["sl_price"]) if open_t.get("sl_price") is not None else None
            side = open_t["side"]
            hit = False
            if sl is not None:
                if side == "BUY" and price <= sl:
                    hit = True
                if side == "SELL" and price >= sl:
                    hit = True
            if hit:
                closed = log_store.close_trade(
                    tid, exit_price=float(sl), exit_reason="SL_HIT", decision=dec
                )
                log_store.log_event(
                    "SL_HIT",
                    trade_id=tid,
                    symbol=symbol,
                    price=sl,
                    action=action,
                    setup_score=score,
                    position_status="CLOSED",
                    message=f"SL hit @ {sl} result_r={closed.get('result_r')}",
                    payload={"closed": closed},
                )
                messages.append(f"EXIT SL_HIT trade#{tid} R={closed.get('result_r')}")
                open_t = None
                state = "FLAT_AFTER_SL"
            else:
                # Early flatten: thesis gone / opposite / NO_TRADE while in position
                h4 = (dec.get("h4") or {}).get("thesis")
                side = open_t["side"]
                flip = (
                    h4 == "UNCLEAR"
                    or action == "NO_TRADE"
                    or (side == "BUY" and h4 == "BEAR")
                    or (side == "SELL" and h4 == "BULL")
                )
                if flip:
                    closed = log_store.close_trade(
                        tid, exit_price=price, exit_reason="THESIS_FLATTEN", decision=dec
                    )
                    log_store.log_event(
                        "EXIT",
                        trade_id=tid,
                        symbol=symbol,
                        price=price,
                        action=action,
                        setup_score=score,
                        position_status="CLOSED",
                        message=f"THESIS_FLATTEN trade#{tid} R={closed.get('result_r')}",
                        payload={"closed": closed, "h4": h4},
                    )
                    messages.append(f"EXIT THESIS_FLATTEN trade#{tid} R={closed.get('result_r')}")
                    open_t = None
                    state = "FLAT_AFTER_FLATTEN"
                else:
                    log_store.log_event(
                        "HOLD",
                        trade_id=tid,
                        symbol=symbol,
                        price=price,
                        action=action,
                        setup_score=score,
                        position_status="OPEN",
                        message=f"HOLD trade#{tid} mfe_r={open_t.get('mfe_r')} mae_r={open_t.get('mae_r')}",
                        payload={"open": {k: open_t.get(k) for k in (
                            "id", "side", "entry_price", "sl_price", "mfe_r", "mae_r"
                        )}},
                    )
                    messages.append(f"HOLD trade#{tid} — no ADD")

    # New entries only if enabled + flat
    if enabled and open_t is None and price is not None:
        if action in ("BUY_PLAN", "SELL_PLAN"):
            side = "BUY" if action == "BUY_PLAN" else "SELL"
            sl = _intended_sl(dec, side)
            intent = {
                "side": side,
                "entry": price,
                "sl": sl,
                "lot": lot,
                "reason": "; ".join((dec.get("reasons_id") or [])[:3]) or action,
            }

            if mem.get("force_protect_wait"):
                log_store.log_event(
                    "REJECT",
                    symbol=symbol,
                    price=price,
                    action=action,
                    setup_score=score,
                    position_status="FLAT",
                    message="REJECT Memory force WAIT — no new risk",
                    payload={"intent": intent, "memory": mem},
                )
                messages.append("REJECT — Memory/big-win: jangan open baru")
                state = "BLOCKED_MEMORY"
            elif sl is None:
                rid = log_store.insert_trade(
                    {
                        "account_mode": account_mode,
                        "symbol": symbol,
                        "side": side,
                        "lot": lot,
                        "status": "REJECTED",
                        "entry_price": price,
                        "sl_price": None,
                        "reject_reason": "NO_SL — guardrail",
                        "violation_no_sl": 1,
                        "decision_action_entry": action,
                        "setup_score_entry": score,
                        "bias_entry": dec.get("bias"),
                        "h4_entry": (dec.get("h4") or {}).get("thesis"),
                        "h1_entry": (dec.get("h1") or {}).get("warning"),
                        "m15_entry": (dec.get("m15") or {}).get("location"),
                        "m5_entry": (dec.get("trigger") or {}).get("reason"),
                        "decision_full_entry": dec,
                        "memory_entry": mem,
                        "notes": "Rejected open: missing SL",
                    }
                )
                log_store.log_event(
                    "REJECT",
                    trade_id=rid,
                    symbol=symbol,
                    price=price,
                    action=action,
                    setup_score=score,
                    position_status="REJECTED",
                    message="REJECT NO_SL",
                    payload={"intent": intent},
                )
                messages.append("REJECT open — tidak ada SL (guardrail)")
                state = "REJECT_NO_SL"
            else:
                risk = abs(price - float(sl))
                zone = dec.get("zone") or {}
                tid = log_store.insert_trade(
                    {
                        "account_mode": account_mode,
                        "symbol": symbol,
                        "side": side,
                        "lot": lot,
                        "status": "OPEN",
                        "entry_price": price,
                        "sl_price": float(sl),
                        "sl_initial": float(sl),
                        "risk_points": risk,
                        "decision_action_entry": action,
                        "setup_score_entry": score,
                        "bias_entry": dec.get("bias"),
                        "h4_entry": (dec.get("h4") or {}).get("thesis"),
                        "h1_entry": (dec.get("h1") or {}).get("warning"),
                        "m15_entry": (dec.get("m15") or {}).get("location"),
                        "m5_entry": (dec.get("trigger") or {}).get("reason"),
                        "zone_lo": zone.get("lo"),
                        "zone_hi": zone.get("hi"),
                        "invalidation": zone.get("invalid"),
                        "reasons_entry": dec.get("reasons_id"),
                        "plan_entry": dec.get("plan_id"),
                        "score_parts_entry": dec.get("score_parts"),
                        "decision_full_entry": dec,
                        "memory_entry": mem,
                    }
                )
                log_store.log_event(
                    "OPEN",
                    trade_id=tid,
                    symbol=symbol,
                    price=price,
                    action=action,
                    setup_score=score,
                    position_status="OPEN",
                    message=f"OPEN {side} @ {price} SL {sl} risk_pts={risk:.2f}",
                    payload={"intent": intent, "trade_id": tid, "decision": dec},
                )
                messages.append(f"OPEN SIM {side} @ {price} SL {sl}")
                open_t = log_store.get_open_trade()
                state = "OPENED"
        else:
            intent = {
                "side": None,
                "entry": price,
                "sl": _intended_sl(dec, "BUY" if (dec.get("bias") == "BULLISH") else "SELL"),
                "lot": lot,
                "reason": f"No open — action={action}",
            }
            state = "WAIT" if action in ("WAIT", "HOLD") else action or "WATCH"
            messages.append(f"No entry — decision {action}")

    elif not enabled:
        messages.append("Agent disabled — decision logged only")
        state = "DISABLED"

    # Equity snapshot for curve
    summary = log_store.eval_summary()
    cum_r = float(summary.get("sum_r") or 0)
    with connect() as conn:
        bal_s = get_meta(conn, "agent_sim_balance")
        balance = float(bal_s) if bal_s else DEFAULT_BALANCE
        # map 1R ≈ $1 sim unit for curve readability (configurable later)
        closed_usd = cum_r * 1.0
        open_pnl = 0.0
        if open_t and price is not None and open_t.get("entry_price") is not None:
            direction = 1.0 if open_t["side"] == "BUY" else -1.0
            pts = (price - float(open_t["entry_price"])) * direction
            open_pnl = pts * (float(open_t["lot"] or lot) / 0.01)
        equity = balance + closed_usd + open_pnl
        peak_s = get_meta(conn, "agent_sim_peak_equity")
        peak = float(peak_s) if peak_s else equity
        peak = max(peak, equity)
        set_meta(conn, "agent_sim_peak_equity", str(peak))
        set_meta(conn, "agent_sim_balance", str(balance))
        dd = ((equity - peak) / peak * 100.0) if peak else 0.0
        conn.commit()

    log_store.record_equity(
        balance=balance,
        equity=equity,
        open_pnl=open_pnl,
        closed_pnl=closed_usd,
        dd_pct=dd,
        open_trade_id=int(open_t["id"]) if open_t else None,
        account_mode=account_mode,
        note=state,
    )

    pos_label = "FLAT"
    if open_t:
        pos_label = f"{open_t['side']} {open_t['lot']} @ {open_t['entry_price']}"

    report = {
        "ts_wib": ts_wib,
        "account_mode": account_mode,
        "enabled": enabled,
        "action": action,
        "setup_score": score,
        "price": price,
        "state": state,
        "position_label": pos_label,
        "position": open_t,
        "intent": intent,
        "messages": messages,
        "violations": (
            int((summary.get("violations") or {}).get("no_sl") or 0)
            + int((summary.get("violations") or {}).get("add") or 0)
            + int((summary.get("violations") or {}).get("grid") or 0)
        ),
        "cum_r": cum_r,
        "eval": summary,
        "desk": "",
    }
    report["desk"] = format_agent_desk(report)
    return report

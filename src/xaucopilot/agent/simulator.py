"""Execution Agent — simulator + optional DEMO MT5 (hard-gated)."""

from __future__ import annotations

import json
from typing import Any

from xaucopilot.agent import log_store
from xaucopilot.agent.costs import DEFAULT_SPREAD_USD, estimate_spread_usd, fill_prices
from xaucopilot.agent.exit_engine import (
    DEFAULT_SCALP_POINTS,
    evaluate_exit,
    favorable_points,
    resolve_exit_personality,
)
from xaucopilot.agent.journal_format import format_trade_journal
from xaucopilot.lifecycle.gate import block_reason, note_exit, note_open
from xaucopilot.agent.snapshot_chart import save_trade_snapshot
from xaucopilot.db.repo import connect, get_meta, init_db, set_meta


DEFAULT_LOT = 0.01
DEFAULT_BALANCE = 100.0


def _current_balance(account_mode: str) -> float:
    if account_mode == "demo":
        try:
            from xaucopilot.agent.mt5_demo import get_account_balance

            return float(get_account_balance().get("balance") or DEFAULT_BALANCE)
        except Exception:
            pass
    with connect() as conn:
        bal_s = get_meta(conn, "agent_sim_balance")
        return float(bal_s) if bal_s else DEFAULT_BALANCE


def _market_character_hint() -> tuple[str | None, int | None]:
    with connect() as conn:
        ch = get_meta(conn, "last_market_character")
        ag = get_meta(conn, "last_aggression")
    try:
        return ch, int(ag) if ag is not None else None
    except Exception:
        return ch, None


def _remember_exit(closed: dict, side: str, reason: str, dec: dict) -> None:
    zone = dec.get("zone") or {}
    if not zone.get("lo") and closed.get("zone_lo") is not None:
        zone = {"lo": closed.get("zone_lo"), "hi": closed.get("zone_hi")}
    note_exit(
        side=side,
        exit_reason=reason,
        result_r=closed.get("result_net_r") if closed.get("result_net_r") is not None else closed.get("result_r"),
        zone=zone,
        price=closed.get("exit_price"),
        mfe_r=closed.get("mfe_r"),
        mae_r=closed.get("mae_r"),
        duration_sec=closed.get("duration_sec"),
        decision=dec,
    )


def _broker_close(open_t: dict, symbol: str, *, volume: float | None = None) -> dict[str, Any]:
    from xaucopilot.agent.mt5_demo import close_position_by_ticket

    ticket = open_t.get("mt5_ticket")
    if not ticket:
        return {"ok": False, "comment": "no mt5_ticket"}
    return close_position_by_ticket(int(ticket), symbol=symbol, volume=volume)



def json_dumps_safe(obj: Any) -> str:
    return json.dumps(obj, default=str, ensure_ascii=False)[:2000]


def _price(dec: dict) -> float | None:
    p = dec.get("price")
    return float(p) if p is not None else None


def _intended_sl(dec: dict, side: str) -> float | None:
    zone = dec.get("zone") or {}
    inv = zone.get("invalid")
    return float(inv) if inv is not None else None


def _ctx(dec: dict, mem: dict, action: str, score: Any) -> dict[str, Any]:
    zone = dec.get("zone") or {}
    h1w = (dec.get("h1") or {}).get("warning")
    return {
        "decision_action_entry": action,
        "setup_score_entry": score,
        "bias_entry": dec.get("bias"),
        "h4_entry": (dec.get("h4") or {}).get("thesis"),
        "h1_entry": h1w,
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
        "tp_logic": "RUNNER",
        "management_state": "HOLD",
        "h1_warning_flag": "YES" if h1w in ("SOFT", "CAUTION") or dec.get("h1", {}).get("fighting") else "NO",
    }


def format_agent_desk(report: dict[str, Any]) -> str:
    pos = report.get("position") or {}
    intent = report.get("intent") or {}
    lines = [
        "=================================================",
        f"EXECUTION AGENT v1 — {str(report.get('account_mode', 'simulator')).upper()}",
        f"Time: {report.get('ts_wib')}",
        "",
        f"POSITION: {report.get('position_label', 'FLAT')}",
        f"STATE: {report.get('state')}",
        "",
        f"Decision ACTION: {report.get('action')}",
        f"Setup score: {report.get('setup_score')}/100",
        f"Price: {report.get('price')}",
        f"Spread model: {report.get('spread_usd')} USD",
        f"Exit mode: {report.get('exit_label') or '-'}",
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
        ticket = pos.get("mt5_ticket")
        mode = pos.get("account_mode") or "?"
        lines += [
            f"Open trade id: {pos.get('id')} uid={pos.get('trade_uid')}",
            f"  DB mode: {mode}  MT5 ticket: {ticket if ticket else 'NONE (PAPER/GHOST)'}",
            f"  Entry {pos.get('entry_price')}  SL {pos.get('sl_price')}",
            f"  Spread entry {pos.get('spread_entry_usd')}",
            f"  MFE_R {pos.get('mfe_r')}  MAE_R {pos.get('mae_r')}",
            "",
        ]
        if not ticket and str(report.get("account_mode")) == "demo":
            lines.append("WARNING: posisi ini PAPER di DB — belum tentu ada di MT5.")
            lines.append("")
    for m in report.get("messages") or []:
        lines.append(f"- {m}")
    lines += [
        "",
        f"Violations: {report.get('violations', 0)}",
        f"Cum net R: {report.get('cum_r')}",
        "=================================================",
    ]
    return "\n".join(lines)


def _open_sim_or_demo(
    *,
    account_mode: str,
    symbol: str,
    side: str,
    lot: float,
    sl: float,
    mid: float,
    dec: dict,
    mem: dict,
    action: str,
    score: Any,
    messages: list[str],
) -> tuple[dict | None, dict]:
    """Returns (open_trade_or_none, intent)."""
    log_store.ensure_agent_tables()
    intent: dict[str, Any] = {
        "side": side,
        "entry": mid,
        "sl": sl,
        "lot": lot,
        "reason": "; ".join((dec.get("reasons_id") or [])[:3]) or action,
    }
    ctx = _ctx(dec, mem, action, score)

    if account_mode == "demo":
        from xaucopilot.agent.mt5_demo import LiveAccountForbidden, market_order

        try:
            od = market_order(side=side, lot=lot, sl=sl, symbol=symbol)
        except LiveAccountForbidden as exc:
            messages.append(f"BLOCKED LIVE: {exc}")
            return None, intent
        except Exception as exc:
            messages.append(f"DEMO order error: {exc}")
            return None, intent
        if not od.get("ok"):
            messages.append(
                f"DEMO order rejected: {od.get('comment')} ret={od.get('retcode')} "
                f"err={od.get('last_error')}"
            )
            log_store.insert_trade(
                {
                    **ctx,
                    "account_mode": "demo",
                    "symbol": symbol,
                    "side": side,
                    "lot": lot,
                    "status": "REJECTED",
                    "entry_price": mid,
                    "sl_price": sl,
                    "reject_reason": str(od.get("comment")),
                    "mt5_order_retcode": od.get("retcode"),
                    "spread_entry_usd": od.get("spread_usd"),
                    "notes": json_dumps_safe(od),
                }
            )
            return None, intent
        ticket = int(od.get("ticket") or 0)
        if ticket <= 0:
            messages.append("DEMO REJECT: retcode OK tapi ticket kosong — tidak dicatat OPEN")
            return None, intent
        entry = float(od["entry_price"])
        risk = abs(entry - float(od.get("sl") or sl))
        tid = log_store.insert_trade(
            {
                **ctx,
                "account_mode": "demo",
                "symbol": symbol,
                "side": side,
                "lot": lot,
                "status": "OPEN",
                "entry_price": entry,
                "sl_price": float(od.get("sl") or sl),
                "sl_initial": float(sl),
                "risk_points": risk,
                "bid_entry": od.get("bid"),
                "ask_entry": od.get("ask"),
                "spread_entry_usd": od.get("spread_usd"),
                "slippage_points": od.get("slippage_points"),
                "mt5_ticket": ticket,
                "mt5_order_retcode": od.get("retcode"),
                "notes": f"login={((od.get('account') or {}).get('login'))} server={((od.get('account') or {}).get('server'))}",
            }
        )
        intent["entry"] = entry
        snap = save_trade_snapshot(tid, kind="entry", symbol=symbol, entry=entry, sl=sl, side=side)
        open_row = log_store.get_open_trade()
        if open_row:
            log_store.update_trade(
                tid,
                {"snapshot_entry_path": snap, "journal_text": format_trade_journal(open_row)},
            )
        log_store.log_event(
            "OPEN",
            trade_id=tid,
            symbol=symbol,
            price=entry,
            action=action,
            setup_score=score,
            position_status="OPEN",
            message=f"DEMO OPEN {side} @ {entry} SL {sl} ticket={od.get('ticket')}",
            payload={"order": od},
        )
        messages.append(f"DEMO OPEN {side} @ {entry} SL {sl} ticket={od.get('ticket')}")
        # attach exit personality
        ch_name, aggr = _market_character_hint()
        pers = resolve_exit_personality(
            balance=_current_balance("demo"), character=ch_name, aggression=aggr
        )
        log_store.update_trade(
            tid,
            {
                "exit_mode": pers["exit_mode"],
                "equity_phase": pers["equity_phase"],
                "tp_target_points": pers["scalp_points"],
                "remaining_lot": float(od.get("lot") or lot),
                "partial_done": 0,
            },
        )
        messages.append(f"Exit plan: {pers['label']} — {pers['note']}")
        return log_store.get_open_trade(account_mode="demo", require_mt5_ticket=True), intent

    # simulator
    spreads = fill_prices(side, mid, DEFAULT_SPREAD_USD)
    entry = spreads["entry_fill"]
    risk = abs(entry - float(sl))
    tid = log_store.insert_trade(
        {
            **ctx,
            "account_mode": "simulator",
            "symbol": symbol,
            "side": side,
            "lot": lot,
            "status": "OPEN",
            "entry_price": entry,
            "sl_price": float(sl),
            "sl_initial": float(sl),
            "risk_points": risk,
            "bid_entry": spreads["bid"],
            "ask_entry": spreads["ask"],
            "spread_entry_usd": spreads["spread_usd"],
        }
    )
    intent["entry"] = entry
    snap = save_trade_snapshot(tid, kind="entry", symbol=symbol, entry=entry, sl=sl, side=side)
    open_row = log_store.get_open_trade()
    if open_row:
        log_store.update_trade(
            tid,
            {
                "snapshot_entry_path": snap,
                "journal_text": format_trade_journal(open_row),
            },
        )
    log_store.log_event(
        "OPEN",
        trade_id=tid,
        symbol=symbol,
        price=entry,
        action=action,
        setup_score=score,
        position_status="OPEN",
        message=f"SIM OPEN {side} @ {entry} SL {sl} spread={spreads['spread_usd']}",
        payload={"fills": spreads},
    )
    messages.append(f"SIM OPEN {side} @ {entry} SL {sl} (spread {spreads['spread_usd']})")
    ch_name, aggr = _market_character_hint()
    pers = resolve_exit_personality(
        balance=_current_balance("simulator"), character=ch_name, aggression=aggr
    )
    log_store.update_trade(
        tid,
        {
            "exit_mode": pers["exit_mode"],
            "equity_phase": pers["equity_phase"],
            "tp_target_points": pers["scalp_points"],
            "remaining_lot": lot,
            "partial_done": 0,
        },
    )
    messages.append(f"Exit plan: {pers['label']} — {pers['note']}")
    return log_store.get_open_trade(account_mode="simulator"), intent


def agent_step(
    payload: dict[str, Any],
    *,
    enabled: bool = True,
    lot: float = DEFAULT_LOT,
    account_mode: str = "simulator",
) -> dict[str, Any]:
    """
    One agent cycle.
    account_mode: 'simulator' (default) | 'demo' (MT5 DEMO only)
    """
    init_db()
    log_store.ensure_agent_tables()
    if account_mode not in ("simulator", "demo"):
        account_mode = "simulator"

    dec = payload.get("decision") or {}
    mem = payload.get("memory") or {}
    symbol = payload.get("symbol") or "XAUUSD"
    ts_wib = payload.get("ts_wib")
    action = dec.get("action")
    score = dec.get("setup_score")
    mid = _price(dec)
    messages: list[str] = []
    intent: dict[str, Any] = {}
    state = "WATCH"
    spread_usd = DEFAULT_SPREAD_USD

    # Try live tick spread when demo (or for logging)
    if account_mode == "demo" and enabled:
        try:
            from xaucopilot.agent.mt5_demo import get_tick

            tick = get_tick(symbol)
            spread_usd = estimate_spread_usd(tick, DEFAULT_SPREAD_USD)
            if mid is None:
                mid = (tick["bid"] + tick["ask"]) / 2.0
        except Exception as exc:
            messages.append(f"tick/spread fallback: {exc}")

    log_store.log_event(
        "DECISION",
        symbol=symbol,
        price=mid,
        action=action,
        setup_score=score,
        position_status="?",
        message=f"cycle action={action} score={score} mode={account_mode}",
        payload={
            "decision": dec,
            "memory_warnings": mem.get("warnings"),
            "ts_wib": ts_wib,
            "spread_usd": spread_usd,
            "account_mode": account_mode,
        },
    )

    # Demo mode: jangan HOLD ghost paper dari simulator (itu penyebab "ada BUY di CMD tapi kosong di MT5")
    if account_mode == "demo" and enabled:
        orphans = log_store.close_orphan_paper_trades()
        if orphans:
            messages.append(
                f"Closed ghost paper trade(s) {orphans} — bukan order MT5. Siap cari entry DEMO."
            )

    open_t = log_store.get_open_trade(
        account_mode="demo" if account_mode == "demo" else None,
        require_mt5_ticket=(account_mode == "demo"),
    )
    if account_mode != "demo":
        open_t = log_store.get_open_trade(account_mode="simulator") or log_store.get_open_trade()
    if open_t:
        state = "HOLD"
        tid = int(open_t["id"])
        if mid is not None:
            log_store.touch_excursions(tid, mid)
            open_t = log_store.get_open_trade() or open_t
            sl = float(open_t["sl_price"]) if open_t.get("sl_price") is not None else None
            side = open_t["side"]
            hit = False
            if sl is not None:
                if side == "BUY" and mid <= sl:
                    hit = True
                if side == "SELL" and mid >= sl:
                    hit = True

            if hit:
                # Demo: broker should close via SL; still close journal at SL
                closed = log_store.close_trade(
                    tid,
                    exit_price=float(sl),
                    exit_reason="SL_HIT",
                    decision=dec,
                    spread_exit_usd=spread_usd,
                    bid_exit=mid - spread_usd / 2,
                    ask_exit=mid + spread_usd / 2,
                )
                log_store.log_event(
                    "SL_HIT",
                    trade_id=tid,
                    symbol=symbol,
                    price=sl,
                    action=action,
                    setup_score=score,
                    position_status="CLOSED",
                    message=f"SL hit R_net={closed.get('result_net_r')} cat={closed.get('post_category')}",
                    payload={"closed": {k: closed.get(k) for k in (
                        "result_net_r", "result_gross_r", "cost_usd_total", "post_category", "journal_text"
                    )}},
                )
                _remember_exit(closed, side, "SL_HIT", dec)
                messages.append(
                    f"EXIT SL_HIT #{tid} R_net={closed.get('result_net_r')} [{closed.get('post_category')}]"
                )
                open_t = None
                state = "FLAT_AFTER_SL"
            else:
                # Exit Engine v2 — TP pencopet / partial (before thesis flatten)
                ch_name, aggr = _market_character_hint()
                bal = _current_balance(account_mode)
                personality = resolve_exit_personality(
                    balance=bal, character=ch_name, aggression=aggr
                )
                # persist personality on open trade if missing
                if not open_t.get("exit_mode"):
                    log_store.update_trade(
                        tid,
                        {
                            "exit_mode": personality["exit_mode"],
                            "equity_phase": personality["equity_phase"],
                            "tp_target_points": personality["scalp_points"],
                            "remaining_lot": open_t.get("lot"),
                        },
                    )
                    open_t = log_store.get_open_trade(
                        account_mode="demo" if account_mode == "demo" else "simulator",
                        require_mt5_ticket=(account_mode == "demo"),
                    ) or open_t

                partial_done = bool(int(open_t.get("partial_done") or 0))
                # If trade already marked SCALP/ATTACK use stored mode for evaluate
                pers = dict(personality)
                if open_t.get("exit_mode"):
                    pers["exit_mode"] = open_t["exit_mode"]
                    if open_t.get("tp_target_points"):
                        pers["scalp_points"] = float(open_t["tp_target_points"])
                ex = evaluate_exit(
                    side=side,
                    entry=float(open_t["entry_price"]),
                    price=mid,
                    personality=pers,
                    partial_done=partial_done,
                )
                if ex:
                    pts_now = favorable_points(side, float(open_t["entry_price"]), mid)
                    if ex["reason"] == "TP_PARTIAL":
                        lot_now = float(open_t.get("remaining_lot") or open_t.get("lot") or lot)
                        close_vol = round(max(0.01, lot_now * 0.5), 2)
                        if account_mode == "demo":
                            cr = _broker_close(open_t, symbol, volume=close_vol)
                            if not cr.get("ok"):
                                messages.append(f"DEMO partial warn: {cr.get('comment')}")
                            else:
                                mid = float(cr.get("exit_price") or mid)
                                spread_usd = float(cr.get("spread_usd") or spread_usd)
                        remain = max(0.01, round(lot_now - close_vol, 2))
                        log_store.update_trade(
                            tid,
                            {
                                "partial_done": 1,
                                "remaining_lot": remain,
                                "lot": remain,
                                "management_state": "RUNNER",
                                "notes": (open_t.get("notes") or "")
                                + f" | TP_PARTIAL +{pts_now:.0f}pts closed {close_vol}",
                            },
                        )
                        log_store.log_event(
                            "TP_PARTIAL",
                            trade_id=tid,
                            symbol=symbol,
                            price=mid,
                            action=action,
                            setup_score=score,
                            position_status="OPEN",
                            message=ex["message"],
                            payload={"points": pts_now, "closed_lot": close_vol, "remain": remain},
                        )
                        messages.append(ex["message"])
                        open_t = log_store.get_open_trade(
                            account_mode="demo" if account_mode == "demo" else "simulator",
                            require_mt5_ticket=(account_mode == "demo"),
                        )
                        state = "RUNNER_AFTER_PARTIAL"
                    else:
                        # TP_SCALP full close
                        exit_px = mid
                        if account_mode == "demo" and open_t.get("mt5_ticket"):
                            cr = _broker_close(open_t, symbol)
                            if cr.get("ok"):
                                exit_px = float(cr["exit_price"])
                                spread_usd = float(cr.get("spread_usd") or spread_usd)
                            else:
                                messages.append(f"DEMO TP close warn: {cr.get('comment')}")
                        fills = fill_prices(side, exit_px, spread_usd)
                        closed = log_store.close_trade(
                            tid,
                            exit_price=float(fills["exit_fill_model"]),
                            exit_reason="TP_SCALP",
                            decision=dec,
                            spread_exit_usd=spread_usd,
                            bid_exit=fills["bid"],
                            ask_exit=fills["ask"],
                        )
                        log_store.log_event(
                            "TP_SCALP",
                            trade_id=tid,
                            symbol=symbol,
                            price=exit_px,
                            action=action,
                            setup_score=score,
                            position_status="CLOSED",
                            message=f"TP_SCALP +{pts_now:.0f}pts R_net={closed.get('result_net_r')}",
                            payload={"points": pts_now, "personality": pers},
                        )
                        _remember_exit(closed, side, "TP_SCALP", dec)
                        messages.append(
                            f"EXIT TP_SCALP #{tid} +{pts_now:.0f} poin "
                            f"R_net={closed.get('result_net_r')}"
                        )
                        open_t = None
                        state = "FLAT_AFTER_TP"

                if open_t is not None:
                    h4 = (dec.get("h4") or {}).get("thesis")
                    # WAIT is not a close. Lifecycle may only block the next entry.
                    flip = (
                        h4 == "UNCLEAR"
                        or action == "NO_TRADE"
                        or (side == "BUY" and h4 == "BEAR")
                        or (side == "SELL" and h4 == "BULL")
                    )
                    if flip:
                        exit_px = mid
                        if account_mode == "demo" and open_t.get("mt5_ticket"):
                            try:
                                cr = _broker_close(open_t, symbol)
                                if cr.get("ok"):
                                    exit_px = float(cr["exit_price"])
                                    spread_usd = float(cr.get("spread_usd") or spread_usd)
                                else:
                                    messages.append(f"DEMO flatten warn: {cr.get('comment')}")
                            except Exception as exc:
                                messages.append(f"DEMO flatten error: {exc}")
                        fills = fill_prices(side, exit_px, spread_usd)
                        closed = log_store.close_trade(
                            tid,
                            exit_price=float(fills["exit_fill_model"]),
                            exit_reason="THESIS_FLATTEN",
                            decision=dec,
                            spread_exit_usd=spread_usd,
                            bid_exit=fills["bid"],
                            ask_exit=fills["ask"],
                        )
                        log_store.log_event(
                            "EXIT",
                            trade_id=tid,
                            symbol=symbol,
                            price=exit_px,
                            action=action,
                            setup_score=score,
                            position_status="CLOSED",
                            message=f"THESIS_FLATTEN R_net={closed.get('result_net_r')} cat={closed.get('post_category')}",
                            payload={"category": closed.get("post_category"), "review": closed.get("post_review_text")},
                        )
                        _remember_exit(closed, side, "THESIS_FLATTEN", dec)
                        messages.append(
                            f"EXIT THESIS_FLATTEN #{tid} R_net={closed.get('result_net_r')} [{closed.get('post_category')}]"
                        )
                        open_t = None
                        state = "FLAT_AFTER_FLATTEN"
                    elif state != "RUNNER_AFTER_PARTIAL":
                        mgmt = "PROTECT" if (dec.get("h1") or {}).get("fighting") else "HOLD"
                        pts_now = favorable_points(side, float(open_t["entry_price"]), mid)
                        tgt = float(open_t.get("tp_target_points") or DEFAULT_SCALP_POINTS)
                        log_store.update_trade(tid, {"management_state": mgmt})
                        log_store.log_event(
                            "HOLD",
                            trade_id=tid,
                            symbol=symbol,
                            price=mid,
                            action=action,
                            setup_score=score,
                            position_status="OPEN",
                            message=(
                                f"{mgmt} #{tid} +{pts_now:.0f}/{tgt:.0f}pts "
                                f"mode={open_t.get('exit_mode') or pers.get('exit_mode')} — no ADD"
                            ),
                            payload={"management_state": mgmt, "points": pts_now, "tp_target": tgt},
                        )
                        messages.append(
                            f"{mgmt} #{tid} +{pts_now:.0f}/{tgt:.0f} poin "
                            f"({open_t.get('exit_mode') or 'SCALP'}) — no ADD"
                        )

    if enabled and open_t is None and mid is not None:
        if action in ("BUY_PLAN", "SELL_PLAN"):
            side = "BUY" if action == "BUY_PLAN" else "SELL"
            sl = _intended_sl(dec, side)
            intent = {
                "side": side,
                "entry": mid,
                "sl": sl,
                "lot": lot,
                "reason": "; ".join((dec.get("reasons_id") or [])[:3]) or action,
            }
            lc = block_reason(dec)
            if lc:
                # NO NEW ENTRY only. Open positions are not closed here.
                code = lc.split(":", 1)[0].strip()
                log_store.log_event(
                    "LIFECYCLE_BLOCK",
                    symbol=symbol,
                    price=mid,
                    action=action,
                    setup_score=score,
                    position_status="FLAT",
                    message=lc,
                    payload={"code": code, "intent": intent, "closes_position": False},
                )
                messages.append(f"LIFECYCLE WAIT: {lc}")
                state = "LIFECYCLE_WAIT"
            elif mem.get("force_protect_wait"):
                log_store.log_event(
                    "REJECT",
                    symbol=symbol,
                    price=mid,
                    action=action,
                    setup_score=score,
                    position_status="FLAT",
                    message="REJECT Memory force WAIT",
                    payload={"intent": intent},
                )
                messages.append("REJECT — Memory/big-win: no new risk")
                state = "BLOCKED_MEMORY"
            elif sl is None:
                rid = log_store.insert_trade(
                    {
                        **_ctx(dec, mem, action, score),
                        "account_mode": account_mode,
                        "symbol": symbol,
                        "side": side,
                        "lot": lot,
                        "status": "REJECTED",
                        "entry_price": mid,
                        "sl_price": None,
                        "reject_reason": "NO_SL — guardrail",
                        "violation_no_sl": 1,
                        "spread_entry_usd": spread_usd,
                    }
                )
                log_store.log_event(
                    "REJECT",
                    trade_id=rid,
                    symbol=symbol,
                    price=mid,
                    action=action,
                    setup_score=score,
                    position_status="REJECTED",
                    message="REJECT NO_SL",
                    payload={"intent": intent},
                )
                messages.append("REJECT — no SL")
                state = "REJECT_NO_SL"
            else:
                open_t, intent = _open_sim_or_demo(
                    account_mode=account_mode,
                    symbol=symbol,
                    side=side,
                    lot=lot,
                    sl=float(sl),
                    mid=mid,
                    dec=dec,
                    mem=mem,
                    action=action,
                    score=score,
                    messages=messages,
                )
                state = "OPENED" if open_t else "OPEN_FAILED"
                if open_t:
                    note_open(side=side, zone=dec.get("zone") or {}, trade_id=int(open_t["id"]))
        else:
            intent = {
                "side": None,
                "entry": mid,
                "sl": _intended_sl(dec, "BUY" if dec.get("bias") == "BULLISH" else "SELL"),
                "lot": lot,
                "reason": f"No open — action={action}",
            }
            state = "WAIT" if action in ("WAIT", "HOLD") else action or "WATCH"
            messages.append(f"No entry — {action}")
    elif not enabled:
        messages.append("Agent disabled")
        state = "DISABLED"

    summary = log_store.eval_summary()
    cum_r = float(summary.get("sum_r") or 0)
    with connect() as conn:
        bal_s = get_meta(conn, "agent_sim_balance")
        balance = float(bal_s) if bal_s else DEFAULT_BALANCE
        closed_usd = cum_r * 1.0
        open_pnl = 0.0
        if open_t and mid is not None and open_t.get("entry_price") is not None:
            direction = 1.0 if open_t["side"] == "BUY" else -1.0
            pts = (mid - float(open_t["entry_price"])) * direction
            open_pnl = pts * (float(open_t["lot"] or lot) / 0.01)
        equity = balance + closed_usd + open_pnl
        peak_s = get_meta(conn, "agent_sim_peak_equity")
        peak = float(peak_s) if peak_s else equity
        peak = max(peak, equity)
        set_meta(conn, "agent_sim_peak_equity", str(peak))
        set_meta(conn, "agent_sim_balance", str(balance))
        set_meta(conn, "agent_account_mode", account_mode)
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

    ch_name, aggr = _market_character_hint()
    pers = resolve_exit_personality(
        balance=_current_balance(account_mode), character=ch_name, aggression=aggr
    )

    report = {
        "ts_wib": ts_wib,
        "account_mode": account_mode,
        "enabled": enabled,
        "action": action,
        "setup_score": score,
        "price": mid,
        "spread_usd": spread_usd,
        "state": state,
        "position_label": pos_label,
        "position": open_t,
        "intent": intent,
        "messages": messages,
        "exit_label": pers.get("label"),
        "exit_personality": pers,
        "violations": sum(int((summary.get("violations") or {}).get(k) or 0) for k in ("no_sl", "add", "grid")),
        "cum_r": cum_r,
        "eval": summary,
        "desk": "",
    }
    report["desk"] = format_agent_desk(report)
    return report

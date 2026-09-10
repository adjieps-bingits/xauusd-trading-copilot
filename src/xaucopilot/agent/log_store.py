"""Comprehensive Execution Agent logs for forward-test evaluation."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from xaucopilot.config import WIB
from xaucopilot.db.repo import connect, init_db


def _now() -> tuple[str, str]:
    utc = datetime.now(timezone.utc)
    wib = utc.astimezone(ZoneInfo(WIB))
    return utc.isoformat(), wib.strftime("%Y-%m-%d %H:%M:%S WIB")


def _j(obj: Any) -> str:
    return json.dumps(obj, default=str, ensure_ascii=False)


def ensure_agent_tables(conn: sqlite3.Connection | None = None) -> None:
    """Idempotent create + migrate new journal columns on older DBs."""
    init_db()
    own = conn is None
    if own:
        conn = connect()
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(agent_trades)").fetchall()}
        alters = [
            ("trade_uid", "TEXT"),
            ("tp_logic", "TEXT DEFAULT 'RUNNER'"),
            ("bid_entry", "REAL"),
            ("ask_entry", "REAL"),
            ("spread_entry_usd", "REAL"),
            ("bid_exit", "REAL"),
            ("ask_exit", "REAL"),
            ("spread_exit_usd", "REAL"),
            ("commission_usd", "REAL DEFAULT 0"),
            ("slippage_points", "REAL DEFAULT 0"),
            ("slippage_usd", "REAL DEFAULT 0"),
            ("result_gross_usd", "REAL"),
            ("result_net_usd", "REAL"),
            ("result_gross_r", "REAL"),
            ("result_net_r", "REAL"),
            ("cost_usd_total", "REAL"),
            ("management_state", "TEXT"),
            ("h1_warning_flag", "TEXT"),
            ("snapshot_entry_path", "TEXT"),
            ("snapshot_exit_path", "TEXT"),
            ("journal_text", "TEXT"),
            ("post_category", "TEXT"),
            ("post_review_text", "TEXT"),
            ("mt5_ticket", "INTEGER"),
            ("mt5_order_retcode", "INTEGER"),
            ("exit_mode", "TEXT"),
            ("equity_phase", "TEXT"),
            ("tp_target_points", "REAL"),
            ("partial_done", "INTEGER DEFAULT 0"),
            ("remaining_lot", "REAL"),
        ]
        for name, typ in alters:
            if name not in cols:
                conn.execute(f"ALTER TABLE agent_trades ADD COLUMN {name} {typ}")
        conn.commit()
    finally:
        if own:
            conn.close()


def log_event(
    event_type: str,
    *,
    trade_id: int | None = None,
    symbol: str | None = None,
    price: float | None = None,
    action: str | None = None,
    setup_score: int | None = None,
    position_status: str | None = None,
    message: str = "",
    payload: dict | None = None,
) -> int:
    init_db()
    ts_utc, ts_wib = _now()
    with connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO agent_events(
              ts_utc, ts_wib, trade_id, event_type, symbol, price, action,
              setup_score, position_status, message, payload_json
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                ts_utc,
                ts_wib,
                trade_id,
                event_type,
                symbol,
                price,
                action,
                setup_score,
                position_status,
                message,
                _j(payload or {}),
            ),
        )
        conn.commit()
        return int(cur.lastrowid)


def get_open_trade(
    conn: sqlite3.Connection | None = None,
    *,
    account_mode: str | None = None,
    require_mt5_ticket: bool = False,
) -> dict[str, Any] | None:
    own = conn is None
    if own:
        init_db()
        conn = connect()
    try:
        sql = "SELECT * FROM agent_trades WHERE status='OPEN'"
        args: list[Any] = []
        if account_mode:
            sql += " AND account_mode=?"
            args.append(account_mode)
        if require_mt5_ticket:
            sql += " AND mt5_ticket IS NOT NULL AND mt5_ticket != 0"
        sql += " ORDER BY id DESC LIMIT 1"
        row = conn.execute(sql, args).fetchone()
        return dict(row) if row else None
    finally:
        if own:
            conn.close()


def close_orphan_paper_trades(*, reason: str = "ORPHAN_PAPER_VS_DEMO") -> list[int]:
    """Close simulator OPEN rows that have no MT5 ticket (ghost positions)."""
    init_db()
    ensure_agent_tables()
    ts_utc, ts_wib = _now()
    closed_ids: list[int] = []
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT id FROM agent_trades
            WHERE status='OPEN'
              AND (account_mode='simulator' OR mt5_ticket IS NULL OR mt5_ticket=0)
            """
        ).fetchall()
        for r in rows:
            tid = int(r["id"])
            conn.execute(
                """
                UPDATE agent_trades SET
                  status='CLOSED',
                  exit_reason=?,
                  exit_ts_utc=?,
                  exit_ts_wib=?,
                  management_state='EXIT',
                  notes=COALESCE(notes,'') || ' | orphan closed for demo sync',
                  updated_at=?
                WHERE id=?
                """,
                (reason, ts_utc, ts_wib, ts_utc, tid),
            )
            closed_ids.append(tid)
        conn.commit()
    for tid in closed_ids:
        log_event(
            "ORPHAN_CLOSE",
            trade_id=tid,
            message=f"Closed ghost paper trade #{tid} — bukan order MT5",
            position_status="CLOSED",
            payload={"reason": reason},
        )
    return closed_ids


def insert_trade(row: dict[str, Any]) -> int:
    init_db()
    ensure_agent_tables()
    ts_utc, ts_wib = _now()
    trade_uid = row.get("trade_uid") or datetime.now(ZoneInfo(WIB)).strftime("%Y%m%d_%H%M%S")
    with connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO agent_trades(
              account_mode, symbol, side, lot, status,
              entry_price, entry_ts_utc, entry_ts_wib,
              sl_price, sl_initial, tp_price,
              risk_points,
              decision_action_entry, setup_score_entry, bias_entry,
              h4_entry, h1_entry, m15_entry, m5_entry,
              zone_lo, zone_hi, invalidation,
              reasons_entry_json, plan_entry_json, score_parts_entry_json,
              decision_full_entry_json, memory_entry_json,
              reject_reason,
              violation_no_sl, violation_add, violation_grid, violation_other,
              notes, trade_uid, tp_logic,
              bid_entry, ask_entry, spread_entry_usd,
              commission_usd, slippage_points, slippage_usd,
              management_state, h1_warning_flag,
              mt5_ticket, mt5_order_retcode,
              created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                row.get("account_mode", "simulator"),
                row["symbol"],
                row["side"],
                float(row.get("lot", 0.01)),
                row.get("status", "OPEN"),
                row.get("entry_price"),
                row.get("entry_ts_utc") or ts_utc,
                row.get("entry_ts_wib") or ts_wib,
                row.get("sl_price"),
                row.get("sl_initial") or row.get("sl_price"),
                row.get("tp_price"),
                row.get("risk_points"),
                row.get("decision_action_entry"),
                row.get("setup_score_entry"),
                row.get("bias_entry"),
                row.get("h4_entry"),
                row.get("h1_entry"),
                row.get("m15_entry"),
                row.get("m5_entry"),
                row.get("zone_lo"),
                row.get("zone_hi"),
                row.get("invalidation"),
                _j(row.get("reasons_entry") or []),
                _j(row.get("plan_entry") or []),
                _j(row.get("score_parts_entry") or {}),
                _j(row.get("decision_full_entry") or {}),
                _j(row.get("memory_entry") or {}),
                row.get("reject_reason"),
                int(bool(row.get("violation_no_sl"))),
                int(bool(row.get("violation_add"))),
                int(bool(row.get("violation_grid"))),
                row.get("violation_other"),
                row.get("notes"),
                f"{trade_uid}_{row.get('side', 'X')}",
                row.get("tp_logic") or "RUNNER",
                row.get("bid_entry"),
                row.get("ask_entry"),
                row.get("spread_entry_usd"),
                float(row.get("commission_usd") or 0),
                float(row.get("slippage_points") or 0),
                float(row.get("slippage_usd") or 0),
                row.get("management_state") or "HOLD",
                row.get("h1_warning_flag") or "NO",
                row.get("mt5_ticket"),
                row.get("mt5_order_retcode"),
                ts_utc,
                ts_utc,
            ),
        )
        tid = int(cur.lastrowid)
        # finalize uid with id
        conn.execute(
            "UPDATE agent_trades SET trade_uid=? WHERE id=?",
            (f"{datetime.now(ZoneInfo(WIB)).strftime('%Y%m%d')}_{tid:03d}", tid),
        )
        conn.commit()
        return tid


def update_trade(trade_id: int, fields: dict[str, Any]) -> None:
    init_db()
    ensure_agent_tables()
    ts_utc, _ = _now()
    fields = dict(fields)
    fields["updated_at"] = ts_utc
    for k in (
        "reasons_entry_json",
        "plan_entry_json",
        "score_parts_entry_json",
        "decision_full_entry_json",
        "memory_entry_json",
        "decision_full_exit_json",
    ):
        if k in fields and not isinstance(fields[k], str):
            fields[k] = _j(fields[k])
    cols = ", ".join(f"{k}=?" for k in fields)
    vals = list(fields.values()) + [trade_id]
    with connect() as conn:
        conn.execute(f"UPDATE agent_trades SET {cols} WHERE id=?", vals)
        conn.commit()


def close_trade(
    trade_id: int,
    *,
    exit_price: float,
    exit_reason: str,
    decision: dict | None = None,
    result_usd: float | None = None,
    spread_exit_usd: float | None = None,
    bid_exit: float | None = None,
    ask_exit: float | None = None,
    commission_usd: float | None = None,
    slippage_points: float = 0.0,
) -> dict[str, Any]:
    from xaucopilot.agent.costs import categorize_trade, compute_results
    from xaucopilot.agent.journal_format import format_trade_journal
    from xaucopilot.agent.snapshot_chart import save_trade_snapshot

    init_db()
    ensure_agent_tables()
    ts_utc, ts_wib = _now()
    with connect() as conn:
        row = conn.execute("SELECT * FROM agent_trades WHERE id=?", (trade_id,)).fetchone()
        if row is None:
            raise ValueError(f"trade {trade_id} not found")
        t = dict(row)
        entry = float(t["entry_price"])
        side = t["side"]
        risk = float(t["risk_points"] or 0) or abs(entry - float(t["sl_price"] or entry))
        lot = float(t["lot"] or 0.01)
        spread_entry = float(t["spread_entry_usd"] or 0.25)
        spread_exit = float(spread_exit_usd if spread_exit_usd is not None else spread_entry)
        commission = float(commission_usd if commission_usd is not None else (t.get("commission_usd") or 0))

        res = compute_results(
            side=side,
            entry=entry,
            exit_price=exit_price,
            risk_points=risk,
            spread_entry=spread_entry,
            spread_exit=spread_exit,
            commission_usd=commission,
            slippage_points=slippage_points,
            lot=lot,
        )
        if result_usd is not None:
            res["result_net_usd"] = result_usd
            res["result_usd"] = result_usd

        duration = None
        try:
            ent = datetime.fromisoformat(str(t["entry_ts_utc"]).replace("Z", "+00:00"))
            if ent.tzinfo is None:
                ent = ent.replace(tzinfo=timezone.utc)
            duration = (datetime.now(timezone.utc) - ent).total_seconds()
        except Exception:
            duration = None

        dec = decision or {}
        h1w = (dec.get("h1") or {}).get("warning")
        t.update(
            {
                "status": "CLOSED",
                "exit_price": exit_price,
                "exit_ts_utc": ts_utc,
                "exit_ts_wib": ts_wib,
                "exit_reason": exit_reason,
                "bid_exit": bid_exit,
                "ask_exit": ask_exit,
                "spread_exit_usd": spread_exit,
                "commission_usd": commission,
                "slippage_points": slippage_points,
                "result_points": res["result_points"],
                "result_r": res["result_r"],
                "result_usd": res["result_usd"],
                "result_gross_usd": res["result_gross_usd"],
                "result_net_usd": res["result_net_usd"],
                "result_gross_r": res["result_gross_r"],
                "result_net_r": res["result_net_r"],
                "cost_usd_total": res["cost_usd_total"],
                "duration_sec": duration,
                "decision_action_exit": dec.get("action"),
                "setup_score_exit": dec.get("setup_score"),
                "h4_exit": (dec.get("h4") or {}).get("thesis"),
                "h1_exit": h1w,
                "m15_exit": (dec.get("m15") or {}).get("location"),
                "decision_full_exit_json": _j(dec),
                "h1_warning_flag": "YES" if h1w in ("SOFT", "CAUTION", "FIGHT") else (t.get("h1_warning_flag") or "NO"),
                "management_state": "EXIT",
            }
        )
        cat, review = categorize_trade(t)
        t["post_category"] = cat
        t["post_review_text"] = review

        snap_exit = save_trade_snapshot(
            trade_id,
            kind="exit",
            symbol=str(t.get("symbol") or "XAUUSD"),
            entry=entry,
            sl=float(t["sl_price"]) if t.get("sl_price") is not None else None,
            exit_price=exit_price,
            side=side,
        )
        t["snapshot_exit_path"] = snap_exit
        t["journal_text"] = format_trade_journal(t)

        conn.execute(
            """
            UPDATE agent_trades SET
              status='CLOSED',
              exit_price=?, exit_ts_utc=?, exit_ts_wib=?, exit_reason=?,
              bid_exit=?, ask_exit=?, spread_exit_usd=?,
              commission_usd=?, slippage_points=?,
              result_points=?, result_r=?, result_usd=?,
              result_gross_usd=?, result_net_usd=?, result_gross_r=?, result_net_r=?,
              cost_usd_total=?,
              duration_sec=?,
              decision_action_exit=?, setup_score_exit=?,
              h4_exit=?, h1_exit=?, m15_exit=?,
              decision_full_exit_json=?,
              h1_warning_flag=?, management_state=?,
              post_category=?, post_review_text=?,
              snapshot_exit_path=?, journal_text=?,
              updated_at=?
            WHERE id=?
            """,
            (
                exit_price,
                ts_utc,
                ts_wib,
                exit_reason,
                bid_exit,
                ask_exit,
                spread_exit,
                commission,
                slippage_points,
                res["result_points"],
                res["result_r"],
                res["result_usd"],
                res["result_gross_usd"],
                res["result_net_usd"],
                res["result_gross_r"],
                res["result_net_r"],
                res["cost_usd_total"],
                duration,
                dec.get("action"),
                dec.get("setup_score"),
                (dec.get("h4") or {}).get("thesis"),
                h1w,
                (dec.get("m15") or {}).get("location"),
                _j(dec),
                t["h1_warning_flag"],
                "EXIT",
                cat,
                review,
                snap_exit,
                t["journal_text"],
                ts_utc,
                trade_id,
            ),
        )
        conn.commit()
        return t


def touch_excursions(trade_id: int, price: float) -> None:
    """Update MFE/MAE while position open."""
    init_db()
    with connect() as conn:
        row = conn.execute("SELECT * FROM agent_trades WHERE id=? AND status='OPEN'", (trade_id,)).fetchone()
        if not row:
            return
        t = dict(row)
        entry = float(t["entry_price"])
        side = t["side"]
        direction = 1.0 if side == "BUY" else -1.0
        points = (price - entry) * direction
        risk = float(t["risk_points"] or 0) or abs(entry - float(t["sl_price"] or entry))
        mfe = t["mfe_points"]
        mae = t["mae_points"]
        mfe = points if mfe is None else max(float(mfe), points)
        mae = points if mae is None else min(float(mae), points)
        mfe_r = mfe / risk if risk > 1e-9 else None
        mae_r = mae / risk if risk > 1e-9 else None
        ts_utc, _ = _now()
        conn.execute(
            """
            UPDATE agent_trades SET mfe_points=?, mae_points=?, mfe_r=?, mae_r=?, updated_at=?
            WHERE id=?
            """,
            (mfe, mae, mfe_r, mae_r, ts_utc, trade_id),
        )
        conn.commit()


def record_equity(
    *,
    balance: float,
    equity: float,
    open_pnl: float,
    closed_pnl: float,
    dd_pct: float,
    open_trade_id: int | None,
    account_mode: str = "simulator",
    note: str = "",
) -> None:
    init_db()
    ts_utc, ts_wib = _now()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO agent_equity(
              ts_utc, ts_wib, account_mode, balance, equity,
              open_pnl_usd, closed_pnl_usd, dd_pct, open_trade_id, note
            ) VALUES (?,?,?,?,?,?,?,?,?,?)
            """,
            (
                ts_utc,
                ts_wib,
                account_mode,
                balance,
                equity,
                open_pnl,
                closed_pnl,
                dd_pct,
                open_trade_id,
                note,
            ),
        )
        conn.commit()


def list_trades(limit: int = 50, status: str | None = None) -> list[dict[str, Any]]:
    init_db()
    with connect() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM agent_trades WHERE status=? ORDER BY id DESC LIMIT ?",
                (status, int(limit)),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM agent_trades ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [dict(r) for r in rows]


def list_events(limit: int = 100, trade_id: int | None = None) -> list[dict[str, Any]]:
    init_db()
    with connect() as conn:
        if trade_id is not None:
            rows = conn.execute(
                "SELECT * FROM agent_events WHERE trade_id=? ORDER BY id DESC LIMIT ?",
                (trade_id, int(limit)),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM agent_events ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [dict(r) for r in rows]


def eval_summary() -> dict[str, Any]:
    """Forward-test evaluation metrics from closed agent trades."""
    init_db()
    with connect() as conn:
        closed = [dict(r) for r in conn.execute(
            "SELECT * FROM agent_trades WHERE status='CLOSED'"
        ).fetchall()]
        open_n = conn.execute(
            "SELECT COUNT(*) AS n FROM agent_trades WHERE status='OPEN'"
        ).fetchone()["n"]
        rejected = conn.execute(
            "SELECT COUNT(*) AS n FROM agent_trades WHERE status='REJECTED'"
        ).fetchone()["n"]
        viol = conn.execute(
            """
            SELECT
              COALESCE(SUM(violation_no_sl),0) AS no_sl,
              COALESCE(SUM(violation_add),0) AS add_v,
              COALESCE(SUM(violation_grid),0) AS grid_v
            FROM agent_trades
            """
        ).fetchone()

    n = len(closed)
    if n == 0:
        return {
            "closed_trades": 0,
            "open_trades": int(open_n),
            "rejected": int(rejected),
            "violations": {
                "no_sl": int(viol["no_sl"]),
                "add": int(viol["add_v"]),
                "grid": int(viol["grid_v"]),
            },
            "note": "Belum ada trade CLOSED — biarkan simulator jalan.",
        }

    rs = [
        float(
            t["result_net_r"]
            if t.get("result_net_r") is not None
            else (t["result_r"] or 0)
        )
        for t in closed
    ]
    wins = [r for r in rs if r > 0]
    losses = [r for r in rs if r <= 0]
    gross_win = sum(wins)
    gross_loss = abs(sum(losses)) or 1e-9
    equity_curve = []
    cum = 0.0
    peak = 0.0
    max_dd = 0.0
    for r in reversed(rs):  # oldest first — closed list was any order; sort by exit
        pass
    closed_sorted = sorted(closed, key=lambda t: t.get("exit_ts_utc") or t.get("entry_ts_utc") or "")
    for t in closed_sorted:
        cum += float(
            t["result_net_r"]
            if t.get("result_net_r") is not None
            else (t["result_r"] or 0)
        )
        peak = max(peak, cum)
        max_dd = min(max_dd, cum - peak)
        equity_curve.append({"ts": t.get("exit_ts_utc"), "cum_r": round(cum, 3)})

    by_reason: dict[str, int] = {}
    for t in closed:
        k = t.get("exit_reason") or "?"
        by_reason[k] = by_reason.get(k, 0) + 1

    cats: dict[str, int] = {}
    cost_eaten = 0
    for t in closed:
        c = t.get("post_category") or "?"
        cats[c] = cats.get(c, 0) + 1
        gr = t.get("result_gross_r")
        nr = t.get("result_net_r")
        if gr is not None and nr is not None and float(gr) > 0 and float(nr) <= 0:
            cost_eaten += 1

    return {
        "closed_trades": n,
        "open_trades": int(open_n),
        "rejected": int(rejected),
        "winrate": round(len(wins) / n, 4),
        "avg_r": round(sum(rs) / n, 4),
        "sum_r": round(sum(rs), 4),
        "avg_win_r": round(sum(wins) / len(wins), 4) if wins else 0.0,
        "avg_loss_r": round(sum(losses) / len(losses), 4) if losses else 0.0,
        "profit_factor_r": round(gross_win / gross_loss, 4),
        "max_dd_r": round(max_dd, 4),
        "avg_mfe_r": round(sum(float(t["mfe_r"] or 0) for t in closed) / n, 4),
        "avg_mae_r": round(sum(float(t["mae_r"] or 0) for t in closed) / n, 4),
        "avg_duration_min": round(sum(float(t["duration_sec"] or 0) for t in closed) / n / 60.0, 2),
        "exit_reasons": by_reason,
        "post_categories": cats,
        "spread_cost_eaten_trades": cost_eaten,
        "violations": {
            "no_sl": int(viol["no_sl"]),
            "add": int(viol["add_v"]),
            "grid": int(viol["grid_v"]),
        },
        "equity_curve_r": equity_curve[-60:],
        "note": "R = NET after spread/cost. Prefer >=100 trades / 30 days before scaling talk.",
    }
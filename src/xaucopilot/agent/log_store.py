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


def ensure_agent_tables(conn: sqlite3.Connection) -> None:
    """Idempotent — init_db already creates; keep for older DBs mid-session."""
    init_db()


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


def get_open_trade(conn: sqlite3.Connection | None = None) -> dict[str, Any] | None:
    own = conn is None
    if own:
        init_db()
        conn = connect()
    try:
        row = conn.execute(
            "SELECT * FROM agent_trades WHERE status='OPEN' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None
    finally:
        if own:
            conn.close()


def insert_trade(row: dict[str, Any]) -> int:
    init_db()
    ts_utc, ts_wib = _now()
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
              notes, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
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
                ts_utc,
                ts_utc,
            ),
        )
        tid = int(cur.lastrowid)
        conn.commit()
        return tid


def update_trade(trade_id: int, fields: dict[str, Any]) -> None:
    init_db()
    ts_utc, _ = _now()
    fields = dict(fields)
    fields["updated_at"] = ts_utc
    # serialize known json fields if passed as objects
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
) -> dict[str, Any]:
    init_db()
    ts_utc, ts_wib = _now()
    with connect() as conn:
        row = conn.execute("SELECT * FROM agent_trades WHERE id=?", (trade_id,)).fetchone()
        if row is None:
            raise ValueError(f"trade {trade_id} not found")
        t = dict(row)
        entry = float(t["entry_price"])
        side = t["side"]
        risk = float(t["risk_points"] or 0) or abs(entry - float(t["sl_price"] or entry))
        direction = 1.0 if side == "BUY" else -1.0
        result_points = (exit_price - entry) * direction
        result_r = (result_points / risk) if risk > 1e-9 else 0.0
        lot = float(t["lot"] or 0.01)
        # Approx: 0.01 lot XAU ≈ $1 per $1 price move (broker-dependent; ok for sim eval)
        if result_usd is None:
            result_usd = result_points * (lot / 0.01)

        duration = None
        try:
            ent = datetime.fromisoformat(str(t["entry_ts_utc"]).replace("Z", "+00:00"))
            if ent.tzinfo is None:
                ent = ent.replace(tzinfo=timezone.utc)
            duration = (datetime.now(timezone.utc) - ent).total_seconds()
        except Exception:
            duration = None

        dec = decision or {}
        conn.execute(
            """
            UPDATE agent_trades SET
              status='CLOSED',
              exit_price=?, exit_ts_utc=?, exit_ts_wib=?, exit_reason=?,
              result_points=?, result_r=?, result_usd=?,
              duration_sec=?,
              decision_action_exit=?, setup_score_exit=?,
              h4_exit=?, h1_exit=?, m15_exit=?,
              decision_full_exit_json=?,
              updated_at=?
            WHERE id=?
            """,
            (
                exit_price,
                ts_utc,
                ts_wib,
                exit_reason,
                result_points,
                result_r,
                result_usd,
                duration,
                dec.get("action"),
                dec.get("setup_score"),
                (dec.get("h4") or {}).get("thesis"),
                (dec.get("h1") or {}).get("warning"),
                (dec.get("m15") or {}).get("location"),
                _j(dec),
                ts_utc,
                trade_id,
            ),
        )
        conn.commit()
        out = dict(t)
        out.update(
            {
                "status": "CLOSED",
                "exit_price": exit_price,
                "exit_reason": exit_reason,
                "result_points": result_points,
                "result_r": result_r,
                "result_usd": result_usd,
                "duration_sec": duration,
            }
        )
        return out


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

    rs = [float(t["result_r"] or 0) for t in closed]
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
        cum += float(t["result_r"] or 0)
        peak = max(peak, cum)
        max_dd = min(max_dd, cum - peak)
        equity_curve.append({"ts": t.get("exit_ts_utc"), "cum_r": round(cum, 3)})

    by_reason: dict[str, int] = {}
    for t in closed:
        k = t.get("exit_reason") or "?"
        by_reason[k] = by_reason.get(k, 0) + 1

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
        "avg_mfe_r": round(
            sum(float(t["mfe_r"] or 0) for t in closed) / n, 4
        ),
        "avg_mae_r": round(
            sum(float(t["mae_r"] or 0) for t in closed) / n, 4
        ),
        "avg_duration_min": round(
            sum(float(t["duration_sec"] or 0) for t in closed) / n / 60.0, 2
        ),
        "exit_reasons": by_reason,
        "violations": {
            "no_sl": int(viol["no_sl"]),
            "add": int(viol["add_v"]),
            "grid": int(viol["grid_v"]),
        },
        "equity_curve_r": equity_curve[-60:],
    }

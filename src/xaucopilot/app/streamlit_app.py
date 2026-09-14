"""Streamlit Copilot — Radar + Trader Memory + Journal (Phase 2–3)."""

from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

import streamlit as st

from xaucopilot.agent.log_store import eval_summary, list_events, list_trades
from xaucopilot.analyst.engine import build_market_map
from xaucopilot.db.repo import connect, get_meta, init_db, set_meta
from xaucopilot.decision.live import build_live_decision
from xaucopilot.decision.observe import list_live_feed, load_latest_decision
from xaucopilot.journal.store import insert_journal, list_journal, violation_stats
from xaucopilot.memory.trader_memory import memory_context, save_profile
from xaucopilot.tpie.behavior_warn import load_trader_profile
from xaucopilot.tpie.engine import build_snapshot, morning_brief


def _auto_refresh(seconds: int, enabled: bool) -> None:
    if not enabled:
        return
    import time

    time.sleep(max(3, int(seconds)))
    st.rerun()


def page_action_card() -> None:
    st.header("Kartu Aksi Live")
    st.caption(
        "Membaca keputusan terakhir dari live loop (jantung realtime). "
        "Jalankan CMD: `python scripts\\copilot_live_loop.py --interval 60`"
    )
    auto = st.checkbox("Auto-refresh tiap 8 detik", value=True, key="auto_action")
    col_b1, col_b2 = st.columns(2)
    with col_b1:
        refresh = st.button("Refresh sekarang", type="primary")
    with col_b2:
        recompute = st.button("Hitung lokal (fallback)")

    payload = None
    if recompute:
        try:
            payload = build_live_decision(has_open_position=False)
        except Exception as exc:
            st.error(f"Gagal hitung lokal: {exc}")
            st.info("Pastikan tabel bars terisi (live_loop / collector).")
            return
    else:
        payload = load_latest_decision()
        if refresh and payload is None:
            st.warning("Belum ada keputusan tersimpan — start live_loop dulu.")

    if not payload or not payload.get("decision"):
        st.warning(
            "Belum ada snapshot dari live loop. Buka CMD A, jalankan "
            "`python scripts\\copilot_live_loop.py --interval 60`, "
            "tunggu 1 siklus, lalu refresh halaman ini."
        )
        _auto_refresh(8, auto)
        return

    dec = payload["decision"]
    st.success(
        f"Last decision: {payload.get('ts_wib') or payload.get('ts_utc') or '?'} · "
        f"MT5 poll: {payload.get('last_poll_utc') or '?'}"
    )
    st.metric("ACTION", dec.get("label_action_id"), dec.get("action"))
    c1, c2, c3 = st.columns(3)
    c1.metric("Skor Setup", f"{dec.get('setup_score')}/100")
    c2.metric("Bias", dec.get("bias"))
    c3.metric("Harga", dec.get("price"))
    if dec.get("blocks_add"):
        st.error("JANGAN ADD risiko baru sekarang.")
    if payload.get("card_id"):
        st.code(payload["card_id"])
    with st.expander("Rincian skor"):
        st.json(dec.get("score_parts"))
    st.caption(
        "ACTION boleh stuck WAIT lama — yang harus bergerak: timestamp + harga + skor. "
        "Kalau timestamp diam → live_loop / MT5 bermasalah."
    )
    _auto_refresh(8, auto)


def page_live_feed() -> None:
    st.header("Live Feed")
    st.caption(
        "Riwayat singkat 'pikiran' Copilot dari tabel snapshots. "
        "ACTION boleh sama; harga/timestamp harus berubah tiap siklus live_loop."
    )
    auto = st.checkbox("Auto-refresh tiap 8 detik", value=True, key="auto_feed")
    limit = st.slider("Baris", 10, 80, 40)
    if st.button("Refresh feed", type="primary"):
        st.rerun()

    rows = list_live_feed(limit)
    if not rows:
        st.info("Feed kosong — jalankan live_loop supaya snapshots terisi.")
        _auto_refresh(8, auto)
        return

    latest = rows[0]
    st.metric("Update terakhir", latest["clock"], latest.get("ts_wib"))
    a, b, c = st.columns(3)
    a.metric("Harga", latest.get("price"))
    b.metric("ACTION", latest.get("action"))
    c.metric("Score", latest.get("score"))

    lines: list[str] = []
    for r in rows:
        lines.append(
            f"{r['clock']}  Price {r.get('price')}  ACTION {r.get('action')}  "
            f"score={r.get('score')}  H4={r.get('h4')} H1={r.get('h1')} M15={r.get('m15')}"
        )
    st.code("\n".join(lines))
    st.dataframe(rows, use_container_width=True)
    _auto_refresh(8, auto)


def page_daily_map() -> None:
    st.header("Daily / Live Map")
    st.caption(
        "Market Analyst v1 — karakter hari + Fib + SNR. "
        "Bukan sinyal 87%. Auto-bot tetap V1 (BUY_PLAN lengkap). "
        "Astro = context only (research NULL)."
    )
    auto = st.checkbox("Auto-refresh tiap 8 detik", value=True, key="auto_map")
    if st.button("Hitung map sekarang", type="primary"):
        st.rerun()
    try:
        mmap = build_market_map()
    except Exception as exc:
        st.error(f"Gagal build map: {exc}")
        st.info("Pastikan live_loop/collector sudah isi bars.")
        _auto_refresh(8, auto)
        return

    ch = mmap.get("character") or {}
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Character", ch.get("label"), ch.get("character"))
    c2.metric("Aggression", f"{ch.get('aggression')}/5")
    c3.metric("Preferred", ch.get("preferred"))
    c4.metric("Price", mmap.get("price"))
    st.code(mmap.get("card") or "")
    with st.expander("Fibonacci"):
        st.json(mmap.get("fibonacci"))
    with st.expander("SNR"):
        st.json(mmap.get("snr"))
    with st.expander("Astro context"):
        st.json(mmap.get("astro_context"))
    st.caption(mmap.get("v1_note"))
    _auto_refresh(8, auto)


def page_agent_desk() -> None:
    st.header("Execution Agent Desk")
    st.caption(
        "Phase A SIMULATOR — paper trade dari Decision v3. "
        "Log lengkap untuk evaluasi (bukan live order). "
        "Jalankan live_loop (agent ON by default)."
    )
    auto = st.checkbox("Auto-refresh tiap 8 detik", value=True, key="auto_agent")
    if st.button("Refresh agent", type="primary"):
        st.rerun()

    summary = eval_summary()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Closed", summary.get("closed_trades", 0))
    c2.metric("Open", summary.get("open_trades", 0))
    c3.metric("Avg R", summary.get("avg_r", "—"))
    c4.metric("Max DD R", summary.get("max_dd_r", "—"))

    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Winrate", summary.get("winrate", "—"))
    c6.metric("PF (R)", summary.get("profit_factor_r", "—"))
    c7.metric("Sum R", summary.get("sum_r", "—"))
    viol = summary.get("violations") or {}
    c8.metric("Violations", int(viol.get("no_sl", 0)) + int(viol.get("add", 0)) + int(viol.get("grid", 0)))

    with st.expander("Eval summary JSON", expanded=True):
        st.json(summary)

    st.subheader("Trades (eval)")
    trades = list_trades(40)
    if trades:
        st.dataframe(trades, use_container_width=True)
    else:
        st.info("Belum ada agent_trades — biarkan live_loop jalan sampai ada BUY_PLAN/SELL_PLAN.")

    st.subheader("Event log (komprehensif)")
    events = list_events(80)
    if events:
        lines = [
            f"{e.get('ts_wib')} [{e.get('event_type')}] px={e.get('price')} "
            f"act={e.get('action')}  {e.get('message')}"
            for e in events
        ]
        st.code("\n".join(lines))
        st.dataframe(events, use_container_width=True)
    else:
        st.info("Belum ada agent_events.")

    st.subheader("Closed trade journals")
    closed = [t for t in trades if t.get("status") == "CLOSED"]
    if closed:
        pick = st.selectbox(
            "Trade",
            options=[t["id"] for t in closed],
            format_func=lambda i: f"#{i} {next(t['side'] for t in closed if t['id']==i)} "
            f"R_net={next((t.get('result_net_r') for t in closed if t['id']==i), None)} "
            f"[{next((t.get('post_category') for t in closed if t['id']==i), '?')}]",
        )
        chosen = next(t for t in closed if t["id"] == pick)
        st.code(chosen.get("journal_text") or "(journal kosong)")
        if chosen.get("snapshot_entry_path"):
            try:
                st.image(chosen["snapshot_entry_path"], caption="entry snapshot")
            except Exception:
                st.caption(chosen["snapshot_entry_path"])
        if chosen.get("snapshot_exit_path"):
            try:
                st.image(chosen["snapshot_exit_path"], caption="exit snapshot")
            except Exception:
                st.caption(chosen["snapshot_exit_path"])
    st.caption(
        "Export: `python scripts\\copilot_agent_export.py` → data/copilot/exports/ "
        "(CSV/JSON/journals). Demo orders: live_loop `--demo` (LIVE blocked)."
    )
    _auto_refresh(8, auto)

def _expected_password() -> str | None:
    env = os.environ.get("COPILOT_UI_PASSWORD", "").strip()
    if env:
        return env
    try:
        return str(st.secrets.get("password", "")).strip() or None
    except Exception:
        return None


def require_login() -> bool:
    """Simple shared-password gate for public VPS exposure."""
    expected = _expected_password()
    if not expected:
        return True
    if st.session_state.get("authed"):
        return True
    st.title("XAUUSD Copilot — Login")
    pw = st.text_input("Password", type="password")
    if st.button("Enter") and pw == expected:
        st.session_state["authed"] = True
        st.rerun()
    elif pw:
        st.warning("Wrong password")
    st.stop()
    return False


def page_radar() -> None:
    st.header("Market Radar")
    st.caption("TPIE decision-support — Permission ≠ entry. No auto BUY. Signal Lab = Phase 4.")

    init_db()
    with connect() as conn:
        pnl_default = get_meta(conn, "session_pnl_pct") or "0"
        big_default = (get_meta(conn, "big_win_flag") or "0") in ("1", "true", "True")

    col_a, col_b, col_c = st.columns(3)
    with col_a:
        session_pnl = st.number_input("Session PnL % (manual)", value=float(pnl_default), step=10.0)
    with col_b:
        big_win = st.checkbox("Big win flag (Jan-29 patch)", value=big_default)
    with col_c:
        has_pos = st.checkbox("I have an open position", value=False)

    if st.button("Save behavior flags"):
        with connect() as conn:
            set_meta(conn, "session_pnl_pct", str(session_pnl))
            set_meta(conn, "big_win_flag", "1" if big_win else "0")
            conn.commit()
        st.success("Saved")

    if st.button("Refresh snapshot", type="primary") or "snap" not in st.session_state:
        with connect() as conn:
            set_meta(conn, "session_pnl_pct", str(session_pnl))
            set_meta(conn, "big_win_flag", "1" if big_win else "0")
            conn.commit()
        st.session_state["snap"] = build_snapshot(has_open_position=has_pos)

    snap = st.session_state.get("snap")
    if not snap:
        st.warning("No snapshot — run collector first.")
        return

    st.subheader(f"{snap.get('symbol')} @ {snap.get('price')}")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("H4 thesis", snap["h4"].get("thesis"))
    c2.metric("H1 warning", snap["h1"].get("warning"))
    c3.metric("M15 location", snap["m15"].get("location"))
    c4.metric("STATE", snap["decision"].get("state"))

    st.info(snap["decision"].get("action"))
    if snap["decision"].get("blocks_add"):
        st.error("ADD BLOCKED — do not increase risk.")
    else:
        st.success("ADD only if manual M5 checklist also passes.")

    st.markdown("### Reasons / Memory")
    st.write(f"- H4: {snap['h4'].get('reason')}")
    st.write(f"- H1: {snap['h1'].get('reason')}")
    st.write(f"- M15: {snap['m15'].get('reason')}")
    for a in snap.get("behavior", {}).get("alerts") or []:
        st.write(f"- {a}")

    with st.expander("Session brief"):
        st.code(morning_brief(snap))
    st.caption(f"ts={snap.get('ts_utc')}")


def page_memory() -> None:
    st.header("Trader Memory")
    st.caption("Personal profile + journal violation stats — prevents Jan-29 version of you.")

    profile = load_trader_profile()
    with connect() as conn:
        pnl = get_meta(conn, "session_pnl_pct")
        big = (get_meta(conn, "big_win_flag") or "0") in ("1", "true", "True")
    mem = memory_context(float(pnl) if pnl else None, big)

    st.subheader("Active warnings")
    for w in mem["warnings"]:
        st.warning(w)

    st.subheader("Profile")
    style = st.text_input("style", profile.get("style", ""))
    fav = st.text_input("favorite_tf", profile.get("favorite_tf", ""))
    strength = st.text_area("strength (one per line)", "\n".join(profile.get("strength") or []))
    weakness = st.text_area("weakness (one per line)", "\n".join(profile.get("weakness") or []))
    notes = st.text_area("notes", profile.get("notes") or "")
    if st.button("Save profile"):
        save_profile(
            {
                "style": style,
                "favorite_tf": fav,
                "instrument": profile.get("instrument", "XAUUSD"),
                "strength": [x.strip() for x in strength.splitlines() if x.strip()],
                "weakness": [x.strip() for x in weakness.splitlines() if x.strip()],
                "notes": notes,
            }
        )
        st.success("Profile saved")

    st.subheader("Journal violation stats")
    st.json(violation_stats())


def page_journal() -> None:
    st.header("Trade Journal")
    st.caption("Log trades + violations. Feeds decision_history for human-error dataset.")

    snap = st.session_state.get("snap")
    with st.form("journal_form"):
        trade_date = st.date_input("trade_date", value=date.today())
        balance = st.number_input("balance", value=100.0, step=10.0)
        mode = st.selectbox("mode", ["scalp", "intraday", "swing"])
        side = st.selectbox("side", ["BUY", "SELL", "FLAT"])
        h4 = st.text_input("H4", snap["h4"]["thesis"] if snap else "")
        h1 = st.text_input("H1", snap["h1"]["warning"] if snap else "")
        m15 = st.text_input("M15", snap["m15"]["location"] if snap else "")
        state = st.text_input("your state", snap["state"] if snap else "WAIT")
        copilot_state = st.text_input("copilot state", snap["state"] if snap else "")
        entry = st.number_input("entry", value=0.0, format="%.2f")
        sl = st.number_input("SL", value=0.0, format="%.2f")
        tp = st.number_input("TP (optional)", value=0.0, format="%.2f")
        risk_usd = st.number_input("risk_usd", value=1.0, step=0.5)
        result_r = st.number_input("result R", value=0.0, step=0.1)
        setup = st.text_input("setup note", "")
        notes = st.text_area("notes", "")
        st.markdown("**Violations**")
        v_sl = st.checkbox("removed / no SL")
        v_add = st.checkbox("ADD without permission")
        v_rev = st.checkbox("revenge")
        v_fomo = st.checkbox("FOMO / chase")
        v_bore = st.checkbox("boredom entry")
        submitted = st.form_submit_button("Save journal entry")

    if submitted:
        jid = insert_journal(
            {
                "trade_date": str(trade_date),
                "balance": balance,
                "h4": h4,
                "h1": h1,
                "m15": m15,
                "setup": setup,
                "side": side,
                "mode": mode,
                "entry": entry or None,
                "sl": sl or None,
                "tp": tp or None,
                "risk_usd": risk_usd,
                "state": state,
                "copilot_state": copilot_state,
                "copilot_action": snap["decision"]["action"] if snap else None,
                "user_action": side,
                "result_r": result_r,
                "violate_sl": v_sl,
                "violate_add": v_add,
                "violate_revenge": v_rev,
                "violate_fomo": v_fomo,
                "boredom_entry": v_bore,
                "notes": notes,
            }
        )
        st.success(f"Saved journal id={jid}")

    st.subheader("Recent entries")
    rows = list_journal(30)
    if rows:
        st.dataframe(rows, use_container_width=True)
    else:
        st.info("No journal rows yet.")


def main() -> None:
    st.set_page_config(page_title="XAUUSD Copilot", layout="wide")
    require_login()
    if _expected_password() and st.sidebar.button("Logout"):
        st.session_state.pop("authed", None)
        st.rerun()
    page = st.sidebar.radio(
        "Page",
        [
            "Kartu Aksi Live",
            "Daily Map",
            "Live Feed",
            "Agent Desk",
            "Radar",
            "Trader Memory",
            "Journal",
            "Trading Lab",
        ],
    )
    if page == "Trading Lab":
        from xaucopilot.app.lab_app import render as render_lab

        render_lab()
        return
    st.title("XAUUSD Trading Copilot")
    if page == "Kartu Aksi Live":
        page_action_card()
    elif page == "Daily Map":
        page_daily_map()
    elif page == "Live Feed":
        page_live_feed()
    elif page == "Agent Desk":
        page_agent_desk()
    elif page == "Radar":
        page_radar()
    elif page == "Trader Memory":
        page_memory()
    else:
        page_journal()


if __name__ == "__main__":
    main()

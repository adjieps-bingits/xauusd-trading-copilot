"""Streamlit Market Radar — TPIE decision support (no BUY bot)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

import streamlit as st

from xaucopilot.db.repo import connect, get_meta, init_db, set_meta
from xaucopilot.tpie.engine import build_snapshot, morning_brief


def main() -> None:
    st.set_page_config(page_title="XAUUSD Copilot Radar", layout="wide")
    st.title("XAUUSD Market Radar")
    st.caption("TPIE decision-support — Permission ≠ entry. No auto BUY. Signal Lab not in Phase 2.")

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
        st.success("Saved to meta")

    if st.button("Refresh snapshot", type="primary") or "snap" not in st.session_state:
        with connect() as conn:
            set_meta(conn, "session_pnl_pct", str(session_pnl))
            set_meta(conn, "big_win_flag", "1" if big_win else "0")
            conn.commit()
        st.session_state["snap"] = build_snapshot(has_open_position=has_pos)

    snap = st.session_state.get("snap")
    if not snap:
        st.warning("No snapshot — run collector first so bars exist.")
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
        st.success("ADD allowed only if your manual M5 checklist also passes.")

    st.markdown("### Reasons")
    st.write(f"- H4: {snap['h4'].get('reason')}")
    st.write(f"- H1: {snap['h1'].get('reason')}")
    st.write(f"- M15: {snap['m15'].get('reason')}")
    for a in snap.get("behavior", {}).get("alerts") or []:
        st.write(f"- BEHAVIOR: {a}")

    with st.expander("Session / Morning brief"):
        st.code(morning_brief(snap))

    st.caption(f"ts={snap.get('ts_utc')}")


if __name__ == "__main__":
    main()

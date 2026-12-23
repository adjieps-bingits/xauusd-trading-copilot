"""Trading Lab — Persona Lab panel with Capital Simulation and Persona Comparison.

Features:
- Persona selector (Adjie Copilot Baseline vs Franz Framework)
- Realized Net R vs Gross R, Net USD vs Spread Cost
- Fill rate diagnostics (Filled vs Unfilled / Expired)
- Capital & Risk Simulation (Starting Capital, Position Sizing, Equity Curve, Drawdown %)
- Regime Attribution Analysis
- Persona Head-to-Head Comparison Matrix
"""

from __future__ import annotations

import json
from datetime import datetime, time
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from strategies.personas import PERSONAS
from strategies.personas.capital_sim import simulate_capital
from strategies.personas.comparison import compare_personas
from strategies.personas.runner import DEFAULT_LOT, run_replay
from xaucopilot.config import WIB
from xaucopilot.lab.replay import tape_bounds

TZ = ZoneInfo(WIB)
DEFAULT_HORIZON = 96


def _tape_dates() -> tuple:
    start, end = tape_bounds()
    d0 = pd.Timestamp(start).tz_localize("UTC").tz_convert(TZ).date()
    d1 = pd.Timestamp(end).tz_localize("UTC").tz_convert(TZ).date()
    return d0, d1


def _bucket(frame: pd.DataFrame) -> dict:
    wins = frame["result"].eq("WIN")
    losses = frame["result"].eq("LOSS")
    n = int(wins.sum() + losses.sum())
    has_net = "net_r" in frame.columns
    has_gross = "gross_r" in frame.columns
    return {
        "win": int(wins.sum()),
        "lose": int(losses.sum()),
        "open": int(frame["result"].eq("OPEN").sum()),
        "win_rate": None if n == 0 else round(100.0 * int(wins.sum()) / n, 1),
        "avg_gross_r": round(float(frame.loc[wins | losses, "gross_r"].mean()), 3) if n and has_gross else None,
        "avg_net_r": round(float(frame.loc[wins | losses, "net_r"].mean()), 3) if n and has_net else None,
        "net_usd": round(float(frame.loc[wins | losses, "net_usd"].sum()), 2) if n and "net_usd" in frame.columns else (
            round(float(frame.loc[wins | losses, "usd"].sum()), 2) if n else 0.0
        ),
    }


def _persona_result() -> tuple[dict | None, dict]:
    cached = st.session_state.get("persona_result")
    params = st.session_state.get("persona_params")
    if isinstance(cached, dict) and isinstance(params, dict):
        return cached, params
    return None, {}


def render_persona_lab() -> None:
    st.subheader("Persona Lab & Capital Simulator")
    st.caption(
        "Trading Lab Persona Research: Bandingkan Adjie Copilot Baseline dan Franz Framework "
        "dengan M1 reaction lifecycle, realistic fill, model biaya Exness, dan simulasi ketahanan modal."
    )
    persona_labels = {key: cls.label for key, cls in PERSONAS.items()}
    with st.form("persona_form"):
        c1, c2, c3, c4 = st.columns(4)
        strategy = c1.selectbox(
            "Persona", options=list(persona_labels.keys()), format_func=lambda k: persona_labels[k]
        )
        horizon = c2.number_input("Maks Holding (bar M5)", min_value=1, max_value=576, value=DEFAULT_HORIZON, step=1)
        starting_cap = c3.selectbox("Modal Awal ($)", [100.0, 500.0, 1000.0, 5000.0, 10000.0], index=2)
        sizing_mode = c4.selectbox("Position Sizing", ["FIXED_RISK_PCT", "FIXED_LOT"], index=0)

        r1, r2, r3 = st.columns([1, 1, 2])
        risk_pct = r1.number_input("Risk per Trade (%)", min_value=0.25, max_value=5.0, value=1.0, step=0.25)
        fixed_lot = r2.number_input("Fixed Lot", min_value=0.01, max_value=10.0, value=DEFAULT_LOT, step=0.01, format="%.2f")

        d0, d1 = _tape_dates()
        t_from, t_to, _ = st.columns([1, 1, 2])
        date_from = t_from.date_input("Dari (WIB)", value=d0, min_value=d0, max_value=d1)
        date_to = t_to.date_input("Sampai (WIB)", value=d1, min_value=d0, max_value=d1)
        run = st.form_submit_button("Hitung Simulasi", type="primary")

    if run:
        if date_from > date_to:
            st.error("Tanggal mulai lebih besar dari tanggal akhir.")
            return
        start = datetime.combine(date_from, time.min, tzinfo=TZ).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        end = datetime.combine(date_to, time.max, tzinfo=TZ).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        with st.spinner("Menjalankan simulasi persona & modal di atas pita historis..."):
            result = run_replay(
                strategy=strategy,
                symbol="XAUUSD",
                start_date=start,
                end_date=end,
                horizon_bars=int(horizon),
                lot=float(fixed_lot),
            )
            cap_sim = simulate_capital(
                result["trades"],
                starting_balance=float(starting_cap),
                sizing_mode=sizing_mode,
                risk_pct=float(risk_pct),
                fixed_lot=float(fixed_lot),
                start_date=start,
                end_date=end,
            )
            result["capital_sim"] = cap_sim

        st.session_state.persona_result = result
        st.session_state.persona_params = {
            "lot": float(fixed_lot),
            "starting_balance": float(starting_cap),
            "sizing_mode": sizing_mode,
            "risk_pct": float(risk_pct),
            "label": (
                f"{date_from} → {date_to} WIB · {persona_labels[strategy]} · "
                f"Modal ${float(starting_cap):,.0f} · Sizing: {sizing_mode}"
            ),
        }

    result, applied = _persona_result()
    if result is None:
        st.info("Belum ada hasil. Pilih persona, modal, dan tanggal, lalu klik Hitung Simulasi.")
        return
    if applied.get("label"):
        st.caption(str(applied["label"]))

    summary = result["summary"]
    cap = result.get("capital_sim") or {}

    # High-level Metrics Row
    rate = "—" if summary.get("win_rate") is None else f"{summary['win_rate']:.1f}%"
    avg_net = "—" if summary.get("avg_net_r") is None else f"{summary['avg_net_r']:+.3f}R"
    ret_pct = "—" if cap.get("return_pct") is None else f"{cap['return_pct']:+.1f}%"
    max_dd = "—" if cap.get("max_drawdown_pct") is None else f"{cap['max_drawdown_pct']:.1f}%"

    a, b, c, d = st.columns(4)
    a.metric("Ending Balance", f"${cap.get('ending_balance', 0.0):,.2f}", delta=f"{ret_pct} (${cap.get('net_profit_usd', 0.0):+,.2f})")
    b.metric("Win rate", rate, help="Hanya trade FILLED yang sudah CLOSED (WIN/LOSS).")
    c.metric("Avg Net R", avg_net, help=f"Gross: {summary.get('avg_gross_r', 0.0)}R | Net-of-cost")
    d.metric("Max Drawdown", max_dd, help=f"Max DD: ${cap.get('max_drawdown_usd', 0.0):,.2f}")

    tab1, tab2, tab3 = st.tabs(["Kurva Modal & Ketahanan", "Daftar Trade & Breakdown", "Perbandingan Persona (Head-to-Head)"])

    with tab1:
        st.markdown("#### Ketahanan Akun & Kurva Ekuitas")
        c_surv, c_min, c_streak, c_pf = st.columns(4)
        c_surv.metric("Status Akun", "SURVIVED" if cap.get("account_survived") else "RUINED")
        c_min.metric(
            "Modal Min Rekomendasi",
            f"${cap.get('recommended_min_capital', 0.0):,.2f}",
            help="Sizing risk floor (1% risk pd 0.01 lot) + Survival cushion (Worst DD + 5 consecutive loss buffer + 3x margin)",
        )
        c_streak.metric("Losing Streak Terpanjang", f"{cap.get('longest_losing_streak', 0)} trade")
        c_pf.metric("Profit Factor", f"{cap.get('profit_factor', 0.0):.2f}")

        equity_df = cap.get("equity_curve", pd.DataFrame())
        if not equity_df.empty and "balance_after" in equity_df.columns:
            try:
                import altair as alt

                chart_df = equity_df.copy()
                chart_df["datetime"] = pd.to_datetime(chart_df["datetime"])
                y_min = float(chart_df["balance_after"].min())
                y_max = float(chart_df["balance_after"].max())
                y_pad = max(2.0, (y_max - y_min) * 0.20)

                chart = (
                    alt.Chart(chart_df)
                    .mark_line(point=True, color="#00E676", strokeWidth=2)
                    .encode(
                        x=alt.X("datetime:T", title="Waktu"),
                        y=alt.Y(
                            "balance_after:Q",
                            scale=alt.Scale(domain=[max(0.0, y_min - y_pad), y_max + y_pad], zero=False),
                            title="Ekuitas ($)",
                        ),
                        tooltip=[
                            alt.Tooltip("datetime:T", title="Waktu"),
                            alt.Tooltip("balance_after:Q", title="Ekuitas ($)", format="$,.2f"),
                            alt.Tooltip("net_pnl_usd:Q", title="Net PnL ($)", format="+$,.2f"),
                            alt.Tooltip("weapon:N", title="Weapon"),
                            alt.Tooltip("status:N", title="Status"),
                            alt.Tooltip("result:N", title="Hasil"),
                        ],
                    )
                    .properties(height=320)
                )
                st.altair_chart(chart, use_container_width=True)
            except Exception:
                st.line_chart(equity_df.set_index("datetime")["balance_after"], use_container_width=True)

        # Regime Attribution
        st.markdown("#### Regime Attribution (Kapan Persona Ini Menghasilkan Uang?)")
        regime_attr = cap.get("regime_attribution", {})
        if regime_attr:
            attr_rows = []
            for regime, data in regime_attr.items():
                attr_rows.append({
                    "Regime": regime,
                    "Total Trade": data.get("n_trades"),
                    "Win Rate": f"{data.get('win_rate')}%" if data.get("win_rate") is not None else "-",
                    "Net PnL ($)": f"${data.get('net_usd'):+,.2f}",
                    "Kontribusi (%)": f"{data.get('contribution_pct'):+.1f}%",
                })
            st.dataframe(pd.DataFrame(attr_rows), hide_index=True, use_container_width=True)
        else:
            st.caption("Belum ada data atribusi regime.")

    with tab2:
        trades = result["trades"]
        if trades is None or trades.empty:
            st.info("Tidak ada sinyal pada rentang ini.")
        else:
            wib_all = pd.to_datetime(trades["datetime"]).dt.tz_localize("UTC").dt.tz_convert(TZ)
            shown = trades.assign(waktu_wib=wib_all.dt.strftime("%Y-%m-%d %H:%M"))
            pick_result = st.selectbox("Filter hasil trade", ["SEMUA", "WIN", "LOSS", "OPEN", "CANCELLED", "EARLY_EXIT"], index=0)
            if pick_result != "SEMUA":
                shown = shown.loc[shown["result"].eq(pick_result) | shown["status"].eq(pick_result)]
            shown = shown.sort_values("datetime", ascending=False)

            display_cols = [
                col for col in [
                    "waktu_wib", "side", "weapon", "intended_entry", "entry", "sl", "tp",
                    "status", "result", "m1_reaction_status", "net_r", "gross_r", "net_usd", "cost_usd", "bars"
                ] if col in shown.columns
            ]
            st.dataframe(shown[display_cols], hide_index=True, use_container_width=True, height=360)

    with tab3:
        st.markdown("#### Head-to-Head Persona Comparison Matrix")
        st.caption("Membandingkan Adjie Copilot Baseline vs Franz Framework pada rentang waktu dan modal yang sama.")
        if st.button("Jalankan Head-to-Head Comparison", type="secondary"):
            with st.spinner("Menjalankan kedua persona di atas pita historis yang sama..."):
                start_ts = result["trades"]["datetime"].min() if not result["trades"].empty else None
                end_ts = result["trades"]["datetime"].max() if not result["trades"].empty else None
                if start_ts is not None and end_ts is not None:
                    res_adjie = run_replay("adjie_copilot", start_date=start_ts, end_date=end_ts)
                    res_franz = run_replay("franz_framework", start_date=start_ts, end_date=end_ts)
                    comp = compare_personas(
                        {"Adjie Baseline": res_adjie, "Franz Framework": res_franz},
                        starting_balance=float(applied.get("starting_balance", 1000.0)),
                        sizing_mode=applied.get("sizing_mode", "FIXED_RISK_PCT"),
                        risk_pct=float(applied.get("risk_pct", 1.0)),
                    )
                    st.dataframe(comp["comparison_table"], hide_index=True, use_container_width=True)
                else:
                    st.info("Pilih rentang tanggal yang memiliki data terlebih dahulu.")

"""Local Trading Lab. No MT5. No orders. Hidden future until you lock a plan."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from xaucopilot.app.tv_chart import render_chart
from xaucopilot.config import WIB
from xaucopilot.lab.replay import (
    REVEAL_BARS,
    bars_asof,
    day_plans,
    decide,
    future_m5,
    score_plan,
    snap_m5,
    tape_bounds,
)
import importlib

from xaucopilot.agent.exit_engine import points_to_price
from xaucopilot.lab import sim_stats as _sim_stats

if not hasattr(_sim_stats, "DEFAULT_HORIZON"):
    _sim_stats = importlib.reload(_sim_stats)

DEFAULT_HORIZON = _sim_stats.DEFAULT_HORIZON
DEFAULT_MIN_SCORE = _sim_stats.DEFAULT_MIN_SCORE
DEFAULT_TP_POINTS = _sim_stats.DEFAULT_TP_POINTS
SIM_PATH = _sim_stats.SIM_PATH
simulate_taken = _sim_stats.simulate_taken
summarize = _sim_stats.summarize
write_sim = _sim_stats.write_sim
from xaucopilot.lab.store import open_case, save_results
from xaucopilot.app.persona_lab_panel import render_persona_lab

def configure_page() -> None:
    st.set_page_config(page_title="Trading Lab", layout="wide")
TZ = ZoneInfo(WIB)
_WINDOW = {"M5": 300, "M15": 240, "H1": 200, "H4": 160}


def _wib_to_utc_naive(day, clock: time) -> pd.Timestamp:
    local = datetime.combine(day, clock, tzinfo=TZ)
    return pd.Timestamp(local.astimezone(ZoneInfo("UTC")).replace(tzinfo=None))


def _unix(ts: pd.Timestamp) -> int:
    t = pd.Timestamp(ts)
    if t.tzinfo is None:
        t = t.tz_localize("UTC")
    return int(t.timestamp())


def _markers(decision_ts: pd.Timestamp, revealed: dict | None) -> list[dict]:
    marks = [
        {
            "time": _unix(decision_ts),
            "position": "aboveBar",
            "color": "#f5c542",
            "shape": "circle",
            "text": "KEPUTUSAN",
        }
    ]
    if not revealed:
        return marks
    for actor in ("human", "copilot"):
        hit = revealed.get(actor) or {}
        if not hit.get("exit_ts") or hit.get("result") not in ("WIN", "LOSS"):
            continue
        loss = hit.get("result") == "LOSS"
        marks.append(
            {
                "time": _unix(pd.Timestamp(hit["exit_ts"])),
                "position": "belowBar" if loss else "aboveBar",
                "color": "#ef5350" if loss else "#26a69a",
                "shape": "arrowDown" if loss else "arrowUp",
                "text": f"{actor} {hit.get('status')}",
            }
        )
    return marks


def _active_copilot() -> dict:
    if st.session_state.get("locked"):
        return st.session_state.locked.get("copilot") or {}
    if st.session_state.get("lab_mode") == "Adjie with Copilot":
        return st.session_state.get("preview") or {}
    return {}


def _price_lines() -> list[dict]:
    locked = st.session_state.get("locked") or {}
    human = locked.get("human") or {}
    sug = (_active_copilot().get("suggested") or {})
    lines = []
    for title, raw, color in (
        ("Entry", human.get("entry"), "#2962ff"),
        ("SL", human.get("sl"), "#ef5350"),
        ("TP kamu", human.get("tp"), "#26a69a"),
        ("Entry copilot", sug.get("entry"), "#f5c542"),
        ("SL copilot", sug.get("sl"), "#ff9800"),
        ("TP copilot", sug.get("tp"), "#66bb6a"),
    ):
        try:
            if raw in (None, ""):
                continue
            lines.append({"title": title, "price": float(raw), "color": color})
        except (TypeError, ValueError):
            continue
    return lines


def _map_lines(dec: dict | None) -> list[dict]:
    if not dec or not st.session_state.get("show_map"):
        return []
    lines = []
    fib = dec.get("lab_fib_map") or {}
    if fib.get("ok"):
        for key in ("38.2", "50.0", "61.8"):
            price = (fib.get("levels") or {}).get(key)
            if price is not None:
                lines.append({"title": f"Fib {key}", "price": float(price), "color": "#ce93d8"})
    snr = dec.get("lab_snr_map") or {}
    for item in (snr.get("supports") or [])[:3]:
        lines.append({"title": "S", "price": float(item["price"]), "color": "#26a69a"})
    for item in (snr.get("resistances") or [])[:3]:
        lines.append({"title": "R", "price": float(item["price"]), "color": "#ef5350"})
    return lines


def _show_copilot(dec: dict) -> None:
    sug = dec.get("suggested") or {}
    st.write(f"{dec.get('label_action_id')} · skor setup {dec.get('setup_score')}/100")
    st.caption("Skor itu kelengkapan checklist, bukan persentase menang.")
    st.write(f"Tren / bias {dec.get('bias')} · {dec.get('lab_character_label')}")
    h4 = (dec.get("h4") or {}).get("reason")
    h1 = (dec.get("h1") or {}).get("reason")
    m15 = (dec.get("m15") or {}).get("reason")
    trig = (dec.get("trigger") or {}).get("reason")
    st.write(f"H4: {h4}")
    st.write(f"H1: {h1}")
    st.write(f"M15: {m15}")
    st.write(f"M5: {trig}")
    st.write(f"Saran entry {sug.get('entry')} · SL {sug.get('sl')} · TP {sug.get('tp')}")
    st.write(sug.get("note") or "")
    st.write(dec.get("lab_fib"))
    st.write(dec.get("lab_snr"))
    for line in dec.get("reasons_id") or []:
        st.caption(line)


@st.cache_data
def _load_sim(mtime: float) -> pd.DataFrame:
    return pd.read_parquet(SIM_PATH)


def _monitor_trades() -> tuple[pd.DataFrame | None, dict]:
    cached = st.session_state.get("monitor_trades")
    params = st.session_state.get("monitor_params")
    if isinstance(cached, pd.DataFrame) and isinstance(params, dict):
        return cached, params
    if not SIM_PATH.exists():
        return None, {}
    return _load_sim(SIM_PATH.stat().st_mtime), {
        "tp_points": DEFAULT_TP_POINTS,
        "sl_points": None,
        "min_score": DEFAULT_MIN_SCORE,
        "horizon": DEFAULT_HORIZON,
        "lot": 0.01,
        "date_from": None,
        "date_to": None,
        "label": "Default · TP 150 poin · SL zona · skor 70 · 12 bar M5 · seluruh pita",
    }


def _tape_dates() -> tuple:
    start, end = tape_bounds()
    d0 = pd.Timestamp(start).tz_localize("UTC").tz_convert(TZ).date()
    d1 = pd.Timestamp(end).tz_localize("UTC").tz_convert(TZ).date()
    return d0, d1


def _clip_wib(trades: pd.DataFrame, date_from, date_to) -> pd.DataFrame:
    if trades is None or trades.empty or date_from is None or date_to is None:
        return trades
    wib = pd.to_datetime(trades["datetime"]).dt.tz_localize("UTC").dt.tz_convert(TZ)
    start = pd.Timestamp(datetime.combine(date_from, time.min), tz=TZ)
    end = pd.Timestamp(datetime.combine(date_to, time.max), tz=TZ)
    return trades.loc[(wib >= start) & (wib <= end)].copy()


def _sim_panel() -> None:
    st.subheader("Simulasi copilot")
    st.caption("Angka di form ini hanya untuk monitor. Chart dan dua mode main tetap pakai logika sekarang.")
    with st.form("monitor_form"):
        c1, c2, c3, c4, c5, c6 = st.columns(6)
        tp_points = c1.number_input("TP (poin)", min_value=10, max_value=2000, value=int(DEFAULT_TP_POINTS), step=10)
        sl_mode = c2.selectbox("SL", ["Zona invalid", "Poin tetap"])
        sl_points = c3.number_input("SL (poin)", min_value=10, max_value=2000, value=150, step=10)
        min_score = c4.number_input("Skor minimum", min_value=0, max_value=100, value=DEFAULT_MIN_SCORE, step=5)
        horizon = c5.number_input("Tunggu (bar M5)", min_value=1, max_value=48, value=DEFAULT_HORIZON, step=1)
        lot = c6.number_input("Lot", min_value=0.01, max_value=100.0, value=0.01, step=0.01, format="%.2f")
        d0, d1 = _tape_dates()
        t_from, t_to, _ = st.columns([1, 1, 3])
        date_from = t_from.date_input("Dari (WIB)", value=d0, min_value=d0, max_value=d1)
        date_to = t_to.date_input("Sampai (WIB)", value=d1, min_value=d0, max_value=d1)
        run = st.form_submit_button("Hitung", type="primary")
    st.caption("SL poin dipakai hanya jika SL = Poin tetap. Default SL = invalidasi zona, bukan jarak tetap. 150 poin = 1.50 harga. Tanggal memotong entry saja, aturan satu posisi tetap dari seluruh pita.")
    use_sl = None if sl_mode == "Zona invalid" else float(sl_points)
    is_default = (
        int(tp_points) == int(DEFAULT_TP_POINTS)
        and use_sl is None
        and int(min_score) == DEFAULT_MIN_SCORE
        and int(horizon) == DEFAULT_HORIZON
        and float(lot) == 0.01
    )
    if run:
        if date_from > date_to:
            st.error("Tanggal mulai lebih besar dari tanggal akhir.")
            return
        with st.spinner("Menghitung..."):
            if is_default and SIM_PATH.exists():
                trades = _load_sim(SIM_PATH.stat().st_mtime)
            elif is_default:
                trades, _ = write_sim()
            else:
                trades = simulate_taken(
                    min_score=int(min_score),
                    tp_points=float(tp_points),
                    sl_points=use_sl,
                    horizon=int(horizon),
                )
            if float(lot) != 0.01:
                trades = trades.assign(usd=(trades["usd"] * (float(lot) / 0.01)).round(2))
            trades = _clip_wib(trades, date_from, date_to)
        sl_txt = "zona" if use_sl is None else f"{int(sl_points)} poin"
        st.session_state.monitor_params = {
            "tp_points": float(tp_points),
            "sl_points": use_sl,
            "min_score": int(min_score),
            "horizon": int(horizon),
            "lot": float(lot),
            "date_from": date_from,
            "date_to": date_to,
            "label": (
                f"{date_from} → {date_to} WIB · TP {int(tp_points)} poin · SL {sl_txt} · "
                f"skor {int(min_score)} · {int(horizon)} bar M5 · lot {float(lot):.2f}"
            ),
        }
        st.session_state.monitor_trades = trades
    trades, applied = _monitor_trades()
    if trades is None:
        st.info("Belum ada hasil. Klik Hitung.")
        return
    if applied.get("label"):
        st.caption(str(applied["label"]))
    summary = summarize(trades)
    rate = "—" if summary["win_rate"] is None else f"{summary['win_rate']:.1f}%"
    a, b, c, d = st.columns(4)
    a.metric("Win rate", rate, help="Hanya WIN dan LOSS. OPEN tidak dihitung.")
    b.metric("Win USD", f"{summary['win_usd']:,.2f}")
    c.metric("Lose USD", f"{summary['lose_usd']:,.2f}")
    d.metric("Net USD", f"{summary['net_usd']:,.2f}")
    tp_usd = points_to_price(float(applied.get("tp_points") or DEFAULT_TP_POINTS))
    st.caption(
        f"Lot {float(applied.get('lot') or 0.01):.2f} · $1 per $1 harga · {summary['wins']} win · "
        f"{summary['losses']} lose · {summary['open']} open. "
        f"TP yang dipakai {tp_usd:.2f} harga. Satu posisi. "
        "Spread belum dipotong. Bukan janji untung."
    )
    closed = trades.loc[trades["result"].isin(["WIN", "LOSS"])]

    def _bucket(frame: pd.DataFrame) -> dict:
        wins = frame["result"].eq("WIN")
        losses = frame["result"].eq("LOSS")
        n = int(wins.sum() + losses.sum())
        return {
            "win": int(wins.sum()),
            "lose": int(losses.sum()),
            "open": int(frame["result"].eq("OPEN").sum()),
            "win_rate": None if n == 0 else round(100.0 * int(wins.sum()) / n, 1),
            "win_usd": round(float(frame.loc[wins, "usd"].sum()), 2),
            "lose_usd": round(float(frame.loc[losses, "usd"].sum()), 2),
            "net_usd": round(float(frame.loc[wins | losses, "usd"].sum()), 2),
        }

    by_side = pd.DataFrame([{**{"sisi": side}, **_bucket(grp)} for side, grp in trades.groupby("side")])
    wib = pd.to_datetime(trades["datetime"]).dt.tz_localize("UTC").dt.tz_convert(TZ)
    by_year_src = trades.assign(tahun=wib.dt.year)
    by_year = pd.DataFrame([{**{"tahun": int(year)}, **_bucket(grp)} for year, grp in by_year_src.groupby("tahun")])
    t1, t2 = st.columns(2)
    t1.markdown("**Per sisi**")
    t1.dataframe(by_side, hide_index=True, use_container_width=True)
    t2.markdown("**Per tahun (WIB)**")
    t2.dataframe(by_year, hide_index=True, use_container_width=True)
    shown = trades.assign(waktu_wib=wib.dt.strftime("%Y-%m-%d %H:%M"))
    pick = st.selectbox("Daftar trade", ["LOSS", "WIN", "OPEN", "SEMUA"], index=0)
    if pick != "SEMUA":
        shown = shown.loc[shown["result"].eq(pick)]
    shown = shown.sort_values("datetime", ascending=False)
    st.dataframe(
        shown[["waktu_wib", "side", "entry", "sl", "tp", "score", "status", "result", "usd", "bars"]],
        hide_index=True,
        use_container_width=True,
        height=420,
    )
    st.caption(f"{len(shown)} baris ditampilkan · {len(closed)} trade tutup masuk win rate.")


def render() -> None:
    st.title("Trading Lab")
    mode = st.radio(
        "Mode",
        ["Adjie vs Copilot", "Adjie with Copilot", "Monitor", "Persona Lab"],
        horizontal=True,
        key="lab_mode",
    )
    if mode == "Monitor":
        st.caption("Monitor saja. Chart, kursor, dan dua mode main tidak berubah.")
        _sim_panel()
        return
    if mode == "Persona Lab":
        render_persona_lab()
        return
    with_copilot = mode == "Adjie with Copilot"
    if with_copilot:
        st.caption("With: copilot baca duluan. Kamu yang tentukan buy/sell, TP, dan SL.")
    else:
        st.caption("Vs: kamu isi dulu. Copilot baru muncul setelah keputusan dikunci.")
    st.caption("Laptop saja. Tidak kirim order. Engine keputusan sama dengan Live.")
    try:
        start, end = tape_bounds()
    except FileNotFoundError as exc:
        st.error(str(exc))
        return
    st.caption(f"Pita UTC {start} → {end}. Jam di form adalah WIB.")

    if st.session_state.get("_mode_applied") != mode:
        st.session_state._mode_applied = mode
        st.session_state.locked = None
        st.session_state.revealed = None
        st.session_state.preview = None
        st.session_state.preview_cursor = None

    if "locked" not in st.session_state:
        st.session_state.locked = None
        st.session_state.revealed = None

    c1, c2, c3 = st.columns(3)
    day = c1.date_input("Tanggal (WIB)", value=datetime(2026, 1, 27).date())
    clock = c2.time_input("Jam (WIB)", value=time(8, 0))
    if c3.button("Buka kursor", type="primary"):
        st.session_state.locked = None
        st.session_state.revealed = None
        st.session_state.cursor = str(snap_m5(_wib_to_utc_naive(day, clock)))
        st.session_state.preview = None
        st.session_state.preview_cursor = None

    cursor = st.session_state.get("cursor")
    if not cursor:
        st.info("Pilih tanggal, lalu Buka kursor. Belum ada harga masa depan di layar.")
        return
    cursor_ts = pd.Timestamp(cursor)
    if with_copilot and st.session_state.get("preview_cursor") != str(cursor_ts):
        st.session_state.preview = decide(cursor_ts)
        st.session_state.preview_cursor = str(cursor_ts)
    if not with_copilot:
        st.session_state.preview = None
    wib = cursor_ts.tz_localize("UTC").tz_convert(TZ)
    st.subheader(f"Kursor {wib:%Y-%m-%d %H:%M} WIB · {cursor_ts} UTC")

    if st.session_state.pop("force_m5", False):
        st.session_state["lab_tf"] = "M5"
    bar1, bar2 = st.columns([3, 2])
    tf = bar1.radio("Timeframe", ["M5", "M15", "H1", "H4"], horizontal=True, index=0, key="lab_tf")
    style = bar2.radio("Tampilan", ["Candle", "OHLC bar"], horizontal=True, index=0)
    if with_copilot:
        m1, m2 = st.columns(2)
        if m1.button("Peta SNR / Fib / EMA20 di chart", key="toggle_map"):
            st.session_state.show_map = not st.session_state.get("show_map")
        if m2.button("Rekomendasi copilot hari ini", key="scan_day"):
            start = _wib_to_utc_naive(day, time(0, 0))
            day_end = _wib_to_utc_naive(day + timedelta(days=1), time(0, 0)) - pd.Timedelta(minutes=5)
            end = min(cursor_ts, day_end)
            if end < start:
                st.session_state.day_plans = []
            else:
                with st.spinner("Mencari rencana copilot hari ini, hanya sampai kursor."):
                    st.session_state.day_plans = day_plans(start, end)
            st.session_state.day_plans_key = f"{day}|{cursor_ts}"
        if st.session_state.get("show_map"):
            st.caption("Peta nyala: fib ungu, support hijau, resistance merah, garis kuning EMA20. Ini lokasi, bukan sinyal beli.")
    decision_ts = pd.Timestamp((st.session_state.locked or {}).get("cursor") or cursor)
    revealed = st.session_state.revealed
    view_end = cursor_ts
    if revealed and revealed.get("until"):
        view_end = pd.Timestamp(revealed["until"])
    frame = bars_asof(tf, view_end, _WINDOW[tf])
    if frame.empty:
        st.warning("Tidak ada bar sampai kursor ini.")
        return
    last = frame.iloc[-1]
    title = f"XAUUSDm  {tf}  ·  {len(frame)} bar  ·  O {last.open:.2f}  H {last.high:.2f}  L {last.low:.2f}  C {last.close:.2f}"
    if revealed:
        title = "REVEAL  ·  " + title
    map_on = bool(with_copilot and st.session_state.get("show_map"))
    render_chart(
        frame,
        title=title,
        style="bar" if style == "OHLC bar" else "candle",
        lines=_price_lines() + (_map_lines(_active_copilot()) if map_on else []),
        decision_time=decision_ts if revealed else None,
        markers=_markers(decision_ts, revealed),
        show_ema=map_on,
    )
    if revealed:
        st.caption("Label KEPUTUSAN = saat kamu kunci. Kanan yang berbingkai kuning = bar yang baru dibuka. Geser kiri hanya sebatas jendela chart. Tidak ada bar di depan kursor sebelum reveal.")
    else:
        st.caption("Geser kiri sebatas jendela chart. Kanan berhenti di kursor. Belum ada harga depan.")
    if with_copilot and st.session_state.get("day_plans_key") == f"{day}|{cursor_ts}":
        plans = st.session_state.get("day_plans") or []
        st.markdown("**Head-to-head dengan rencana copilot hari ini**")
        if not plans:
            cursor_day = cursor_ts.tz_localize("UTC").tz_convert(TZ).date()
            if day != cursor_day:
                st.caption("Kosong. Buka kursor di tanggal yang sama dulu. Scan tidak melihat bar setelah kursor.")
            else:
                st.caption("Sampai jam ini copilot tidak punya BUY/SELL plan. Yang ada WAIT.")
        else:
            st.caption("Klik salah satu. Kursor pindah ke saat rencana itu. Kamu yang tentukan buy/sell, TP, SL.")
            for i, plan in enumerate(plans):
                when = pd.Timestamp(plan["cursor"]).tz_localize("UTC").tz_convert(TZ)
                label = (
                    f"{plan['side']} {when:%H:%M} WIB · entry {plan['entry']} · "
                    f"SL {plan['sl']} · TP {plan['tp']} · skor {plan['score']}"
                )
                if st.button(label, key=f"plan-{i}-{plan['cursor']}"):
                    st.session_state.cursor = plan["cursor"]
                    st.session_state.locked = None
                    st.session_state.revealed = None
                    st.session_state.preview = None
                    st.session_state.preview_cursor = None
                    st.session_state.show_map = True
                    st.rerun()

    left, right = st.columns(2)
    with left:
        st.markdown("**Kamu**")
        if st.session_state.locked:
            h = st.session_state.locked["human"]
            st.write(f"{h['direction']} · {h.get('character')}")
            st.write(f"Entry {h.get('entry')} · SL {h.get('sl')} · TP {h.get('tp')}")
            st.write(h.get("reason") or "")
        else:
            sug = ((_active_copilot() if with_copilot else {}).get("suggested") or {})
            side = sug.get("side") if sug.get("side") in ("BUY", "SELL", "WAIT") else "WAIT"
            with st.form(f"human-{mode}-{cursor}"):
                direction = st.selectbox("Bias", ["WAIT", "BUY", "SELL"], index=["WAIT", "BUY", "SELL"].index(side))
                character = st.selectbox("Karakter", ["TREND", "RANGE", "REVERSAL"])
                entry = st.text_input("Entry", value="" if sug.get("entry") is None else str(sug.get("entry")))
                sl = st.text_input("SL", value="" if sug.get("sl") is None else str(sug.get("sl")))
                tp = st.text_input("TP", value="" if sug.get("tp") is None else str(sug.get("tp")))
                reason = st.text_area("Alasan", placeholder="H4 bullish, M15 support")
                confidence = st.slider("Keyakinan 1–5 (bukan probabilitas menang)", 1, 5, 3)
                submit = st.form_submit_button("Kunci keputusan")
            if submit:
                human = {
                    "direction": direction,
                    "character": character,
                    "entry": entry or None,
                    "sl": sl or None,
                    "tp": tp or None,
                    "reason": reason,
                    "confidence": confidence,
                }
                dec = st.session_state.get("preview") if with_copilot and st.session_state.get("preview") else decide(cursor_ts)
                play = "adjie_with_copilot" if with_copilot else "adjie_vs_copilot"
                sid = open_case(str(cursor_ts), human, dec, mode=play)
                st.session_state.locked = {"id": sid, "human": human, "copilot": dec, "cursor": str(cursor_ts)}
                st.rerun()

    with right:
        st.markdown("**Copilot**")
        shown = None
        if st.session_state.locked:
            shown = st.session_state.locked["copilot"]
        elif with_copilot and st.session_state.get("preview"):
            shown = st.session_state.preview
            st.caption("Ini bacaan sebelum kamu kunci. Kamu yang pilih buy/sell, TP, dan SL.")
        if shown is None:
            st.caption("Mode vs: copilot disembunyikan sampai kamu kunci.")
        else:
            _show_copilot(shown)

    if st.session_state.locked and not st.session_state.revealed:
        if st.button(f"Buka {REVEAL_BARS} bar M5 berikutnya"):
            locked = st.session_state.locked
            h = locked["human"]
            entry = _f(h.get("entry"))
            if h["direction"] in ("BUY", "SELL") and entry is None:
                last = bars_asof("M5", pd.Timestamp(locked["cursor"]), 1)
                entry = float(last["close"].iloc[-1]) if not last.empty else None
            sug = locked["copilot"].get("suggested") or {}
            locked_cursor = pd.Timestamp(locked["cursor"])
            path = future_m5(locked_cursor)
            human_sc = score_plan(h["direction"], entry, _f(h.get("sl")), _f(h.get("tp")), locked_cursor)
            cop_sc = score_plan(sug.get("side"), sug.get("entry"), sug.get("sl"), sug.get("tp"), locked_cursor)
            st.session_state.revealed = {
                "human": human_sc,
                "copilot": cop_sc,
                "until": None if path.empty else str(path["datetime"].iloc[-1]),
            }
            st.session_state.force_m5 = True
            st.session_state.lesson_ready = True
            st.rerun()

    if st.session_state.revealed:
        st.markdown("**Reveal**")
        a, b = st.columns(2)
        a.write({"Human": st.session_state.revealed["human"]})
        b.write({"Copilot": st.session_state.revealed["copilot"]})
        lesson = st.text_input("Pelajaran", value="")
        if st.button("Simpan pelajaran"):
            save_results(
                st.session_state.locked["id"],
                st.session_state.revealed["human"],
                st.session_state.revealed["copilot"],
                lesson,
            )
            st.success(f"Tersimpan di data/lab/lab.db kasus #{st.session_state.locked['id']}")


def _f(v):
    if v is None or v == "":
        return None
    return float(v)


def main() -> None:
    configure_page()
    render()


if __name__ == "__main__":
    main()

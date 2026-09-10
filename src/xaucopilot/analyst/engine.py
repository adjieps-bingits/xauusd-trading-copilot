"""Market Analyst Module v1 — Daily / Live Map (not auto-entry)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from xaucopilot.analyst.astro_context import evaluate_astro_context
from xaucopilot.analyst.character import evaluate_character
from xaucopilot.analyst.fibonacci import evaluate_fib
from xaucopilot.analyst.snr import evaluate_snr
from xaucopilot.config import WIB
from xaucopilot.db.repo import connect, init_db, set_meta
from xaucopilot.tpie.data import load_market


def build_market_map(frames: dict | None = None, symbol: str | None = None) -> dict[str, Any]:
    init_db()
    if frames is None:
        with connect() as conn:
            symbol, frames = load_market(conn)
    price = None
    if frames.get("M5") is not None and len(frames["M5"]):
        price = float(frames["M5"]["close"].iloc[-1])
    elif frames.get("M15") is not None and len(frames["M15"]):
        price = float(frames["M15"]["close"].iloc[-1])

    character = evaluate_character(frames)
    fib = evaluate_fib(frames, price)
    snr = evaluate_snr(frames, price)
    astro = evaluate_astro_context()

    # Opportunity plans (NOT V1 auto gates)
    plans: list[str] = []
    ch = character["character"]
    if ch == "TRENDING_BULL":
        plans.append("MODE TREND: fokus BUY pullback — avoid counter SELL.")
        if fib.get("ok") and fib.get("side_bias") == "BUY":
            plans.append(
                f"Fib BUY AREA {fib['area_lo']}–{fib['area_hi']} "
                f"(38.2/50/61.8) — tunggu M5 rejection."
            )
        if snr.get("nearest_support"):
            s = snr["nearest_support"]
            plans.append(f"SNR support ~{s['price']} (str {s['strength']}/10) sebagai area hold/add-plan human.")
    elif ch == "TRENDING_BEAR":
        plans.append("MODE TREND: fokus SELL pullback — avoid counter BUY.")
        if fib.get("ok") and fib.get("side_bias") == "SELL":
            plans.append(
                f"Fib SELL AREA {fib['area_lo']}–{fib['area_hi']} — tunggu M5 rejection."
            )
        if snr.get("nearest_resistance"):
            r = snr["nearest_resistance"]
            plans.append(f"SNR resistance ~{r['price']} (str {r['strength']}/10).")
    elif ch == "RANGE":
        plans.append("MODE RANGE: scalp SNR — jangan mid-chase.")
        if snr.get("nearest_support"):
            s = snr["nearest_support"]
            plans.append(f"BUY plan near support {s['price']} (str {s['strength']}/10).")
        if snr.get("nearest_resistance"):
            r = snr["nearest_resistance"]
            plans.append(f"SELL plan near resistance {r['price']} (str {r['strength']}/10).")
    else:
        plans.append("MODE REVERSAL RISK: kurangi agresi, no ADD, hormati SL.")

    plans.append("Auto-bot tetap pakai V1 gate (BUY_PLAN lengkap) — map ini untuk human + review.")

    now = datetime.now(timezone.utc)
    wib = now.astimezone(ZoneInfo(WIB)).strftime("%Y-%m-%d %H:%M:%S WIB")
    payload = {
        "ts_utc": now.isoformat(),
        "ts_wib": wib,
        "symbol": symbol or "XAUUSD",
        "price": price,
        "character": character,
        "fibonacci": fib,
        "snr": snr,
        "astro_context": astro,
        "plans": plans,
        "v1_note": "Execution Agent hanya eksekusi bila Decision v3 = BUY_PLAN/SELL_PLAN.",
    }
    card = format_market_map(payload)
    payload["card"] = card

    with connect() as conn:
        set_meta(conn, "last_market_map_json", json.dumps(payload, default=str))
        set_meta(conn, "last_market_map_card", card)
        set_meta(conn, "last_market_character", character.get("character", ""))
        set_meta(conn, "last_aggression", str(character.get("aggression", "")))
        conn.commit()
    return payload


def format_market_map(m: dict[str, Any]) -> str:
    ch = m.get("character") or {}
    fib = m.get("fibonacci") or {}
    snr = m.get("snr") or {}
    astro = m.get("astro_context") or {}
    mix = ch.get("plan_mix") or {}
    mix_s = " · ".join(f"{k} {v}%" for k, v in mix.items())
    lines = [
        "================================================",
        "XAUUSD MARKET ANALYST — DAILY / LIVE MAP",
        f"Time: {m.get('ts_wib')}",
        f"Symbol: {m.get('symbol')} @ {m.get('price')}",
        "================================================",
        f"MARKET CHARACTER: {ch.get('label')} ({ch.get('character')})",
        f"AGGRESSION:       {ch.get('aggression')}/5",
        f"PREFERRED:        {ch.get('preferred')}",
        f"PLAN MIX:         {mix_s}",
        f"HINT:             {ch.get('mode_hint')}",
        "",
        "WHY:",
    ]
    for r in ch.get("reasons") or []:
        lines.append(f"  ✓ {r}")
    atr = ch.get("atr") or {}
    lines += [
        f"  · ATR regime: {atr.get('regime')} (pct={atr.get('pct')})",
        "",
        "FIBONACCI (location):",
    ]
    if fib.get("ok"):
        levels = fib.get("levels") or {}
        lines.append(f"  Impulse: {fib.get('direction')} · area {fib.get('area_lo')}–{fib.get('area_hi')}")
        lines.append(f"  38.2={levels.get('38.2')}  50={levels.get('50.0')}  61.8={levels.get('61.8')}")
        lines.append(f"  Near area: {fib.get('near_area')} — {fib.get('note')}")
    else:
        lines.append(f"  {fib.get('reason')}")
    lines += ["", "SNR MAP:"]
    ns = snr.get("nearest_support")
    nr = snr.get("nearest_resistance")
    if ns:
        lines.append(f"  Support ~{ns['price']}  strength {ns['strength']}/10  touches={ns['touches']}")
    if nr:
        lines.append(f"  Resist  ~{nr['price']}  strength {nr['strength']}/10  touches={nr['touches']}")
    if not ns and not nr:
        lines.append("  (level belum cukup)")
    lines += [
        "",
        "ASTRO / TIME CONTEXT:",
        f"  {astro.get('message')}",
        "",
        "TRADING PLANS:",
    ]
    for p in m.get("plans") or []:
        lines.append(f"  - {p}")
    lines += [
        "",
        "NOTE: Confidence di sini = kualitas kondisi, BUKAN % menang.",
        "V1 risk guard tetap: auto entry hanya BUY_PLAN/SELL_PLAN lengkap.",
        "================================================",
    ]
    return "\n".join(lines)

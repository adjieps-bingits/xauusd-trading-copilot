"""Cost / spread helpers for Execution Agent evaluation."""

from __future__ import annotations

from typing import Any

# Exness XAUUSD typical (user/SPV): ~0.2–0.3 USD price distance
DEFAULT_SPREAD_USD = 0.25


def estimate_spread_usd(tick: dict[str, Any] | None = None, fallback: float = DEFAULT_SPREAD_USD) -> float:
    if not tick:
        return float(fallback)
    bid = tick.get("bid")
    ask = tick.get("ask")
    if bid is not None and ask is not None:
        return max(0.0, float(ask) - float(bid))
    if tick.get("spread_usd") is not None:
        return float(tick["spread_usd"])
    return float(fallback)


def fill_prices(side: str, mid: float, spread_usd: float) -> dict[str, float]:
    """Conservative fill model for simulator (BUY pays ask, SELL hits bid)."""
    half = spread_usd / 2.0
    bid = mid - half
    ask = mid + half
    if side == "BUY":
        entry = ask
        exit_px = bid  # when closing long
    else:
        entry = bid
        exit_px = ask
    return {"bid": bid, "ask": ask, "entry_fill": entry, "exit_fill_model": exit_px, "spread_usd": spread_usd}


def compute_results(
    *,
    side: str,
    entry: float,
    exit_price: float,
    risk_points: float,
    spread_entry: float,
    spread_exit: float,
    commission_usd: float = 0.0,
    slippage_points: float = 0.0,
    lot: float = 0.01,
) -> dict[str, float]:
    direction = 1.0 if side == "BUY" else -1.0
    gross_points = (exit_price - entry) * direction
    # Round-trip spread cost in price points + slippage
    cost_points = float(spread_entry or 0) + float(spread_exit or 0) + float(slippage_points or 0)
    net_points = gross_points - cost_points
    risk = float(risk_points) if risk_points and risk_points > 1e-9 else abs(entry - exit_price) or 1.0
    # USD approx: 0.01 lot ≈ $1 per $1 move on many Exness gold specs
    usd_per_point = lot / 0.01
    gross_usd = gross_points * usd_per_point
    cost_usd = cost_points * usd_per_point + float(commission_usd or 0)
    net_usd = gross_usd - cost_usd
    return {
        "result_points": gross_points,
        "result_gross_r": gross_points / risk,
        "result_net_r": net_points / risk,
        "result_r": net_points / risk,  # canonical R = net after cost
        "result_gross_usd": gross_usd,
        "result_net_usd": net_usd,
        "result_usd": net_usd,
        "cost_points": cost_points,
        "cost_usd_total": cost_usd,
    }


def categorize_trade(trade: dict[str, Any]) -> tuple[str, str]:
    """
    Post-trade category (SPV):
    A correct analysis | B wrong direction | C bad timing |
    D bad management | E spread/cost issue
    """
    net_r = float(trade.get("result_net_r") if trade.get("result_net_r") is not None else trade.get("result_r") or 0)
    gross_r = float(trade.get("result_gross_r") if trade.get("result_gross_r") is not None else net_r)
    mfe_r = float(trade.get("mfe_r") or 0)
    mae_r = float(trade.get("mae_r") or 0)
    h4_e = trade.get("h4_entry")
    h4_x = trade.get("h4_exit")
    m15 = trade.get("m15_entry") or ""
    exit_reason = trade.get("exit_reason") or ""

    if gross_r > 0 and net_r <= 0:
        return (
            "E",
            "Gross positif tapi net ≤ 0 — spread/cost memakan edge. Entry terlalu ketat vs biaya Exness ~0.2–0.3.",
        )
    if net_r > 0:
        return (
            "A",
            f"Net R={net_r:.2f} positif dengan exit={exit_reason}. Analisa searah hasil; tetap cek apakah MFE lebih besar (apakah exit terlalu cepat).",
        )
    if h4_e and h4_x and h4_e != h4_x and h4_x in ("BULL", "BEAR", "UNCLEAR"):
        return (
            "B",
            f"Arah/thesis berubah (H4 {h4_e} → {h4_x}). Kemungkinan wrong direction atau thesis sudah invalid.",
        )
    if mfe_r >= 1.0 and net_r < 0:
        return (
            "D",
            f"Pernah MFE R={mfe_r:.2f} lalu tutup rugi (net R={net_r:.2f}). Management/exit terlalu longgar atau SL tersapu setelah runner.",
        )
    if "CHASE" in str(m15).upper() or mae_r <= -1.0:
        return (
            "C",
            f"Timing lemah (M15={m15}, MAE R={mae_r:.2f}). Arah mungkin oke tapi entry terlalu awal/akhir.",
        )
    return (
        "C",
        f"Net R={net_r:.2f}, exit={exit_reason}. Arah/timing belum cukup; bedah H4/H1/M15/M5 di journal.",
    )

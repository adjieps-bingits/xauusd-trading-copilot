"""MT5 DEMO executor — hard-gated. LIVE accounts refused."""

from __future__ import annotations

from typing import Any

from tpie.mt5_data import _import_mt5, init_mt5, resolve_symbol, shutdown_mt5
from xaucopilot.agent.costs import DEFAULT_SPREAD_USD, estimate_spread_usd
from xaucopilot.config import SYMBOL_CANDIDATES


class LiveAccountForbidden(RuntimeError):
    pass


def assert_demo_account(mt5) -> dict[str, Any]:
    acc = mt5.account_info()
    if acc is None:
        raise RuntimeError("MT5 account_info() empty — login dulu.")
    # 0=DEMO, 1=CONTEST, 2=REAL (MetaTrader5)
    trade_mode = int(getattr(acc, "trade_mode", -1))
    mode_name = {0: "DEMO", 1: "CONTEST", 2: "REAL"}.get(trade_mode, str(trade_mode))
    if trade_mode == 2:
        raise LiveAccountForbidden(
            f"LIVE account dilarang (login={acc.login}). Pakai Exness DEMO saja."
        )
    if trade_mode not in (0, 1):
        raise LiveAccountForbidden(
            f"Account trade_mode={mode_name} tidak dikenali sebagai DEMO. Abort."
        )
    return {
        "login": acc.login,
        "balance": float(acc.balance),
        "equity": float(acc.equity),
        "trade_mode": mode_name,
        "server": getattr(acc, "server", ""),
        "company": getattr(acc, "company", ""),
    }


def get_tick(symbol: str | None = None, mt5_path: str | None = None) -> dict[str, Any]:
    init_mt5(mt5_path)
    try:
        mt5 = _import_mt5()
        assert_demo_account(mt5)
        sym = symbol or resolve_symbol(SYMBOL_CANDIDATES)
        tick = mt5.symbol_info_tick(sym)
        if tick is None:
            raise RuntimeError(f"No tick for {sym}")
        spread = float(tick.ask) - float(tick.bid)
        return {
            "symbol": sym,
            "bid": float(tick.bid),
            "ask": float(tick.ask),
            "spread_usd": spread,
            "time": int(tick.time),
            "login": mt5.account_info().login if mt5.account_info() else None,
        }
    finally:
        shutdown_mt5()


def _filling_modes(mt5, info) -> list[int]:
    """Prefer broker-supported filling; fallback IOC→RETURN→FOK."""
    preferred = []
    fm = int(getattr(info, "filling_mode", 0) or 0)
    # SYMBOL_FILLING_* bit flags
    if fm & 1:  # FOK
        preferred.append(mt5.ORDER_FILLING_FOK)
    if fm & 2:  # IOC
        preferred.append(mt5.ORDER_FILLING_IOC)
    if fm & 4:  # RETURN
        preferred.append(mt5.ORDER_FILLING_RETURN)
    for x in (mt5.ORDER_FILLING_IOC, mt5.ORDER_FILLING_RETURN, mt5.ORDER_FILLING_FOK):
        if x not in preferred:
            preferred.append(x)
    return preferred


def _normalize_sl(mt5, info, side: str, price: float, sl: float) -> float:
    """Push SL to satisfy stops_level / freeze_level (common Exness reject cause)."""
    point = float(info.point or 0.01)
    stops = int(getattr(info, "trade_stops_level", 0) or 0)
    freeze = int(getattr(info, "trade_freeze_level", 0) or 0)
    min_pts = max(stops, freeze, 50)  # floor buffer for gold
    min_dist = min_pts * point
    # Extra cushion for XAU spread
    min_dist = max(min_dist, float(info.spread or 0) * point * 2, 0.5)

    sl = float(sl)
    if side == "BUY":
        if price - sl < min_dist:
            sl = price - min_dist
    else:
        if sl - price < min_dist:
            sl = price + min_dist

    digits = int(getattr(info, "digits", 2) or 2)
    return round(sl, digits)


def _find_position(mt5, symbol: str, side: str, magic: int = 260910):
    positions = mt5.positions_get(symbol=symbol) or []
    want = mt5.POSITION_TYPE_BUY if side == "BUY" else mt5.POSITION_TYPE_SELL
    # newest matching magic first, else any same side
    matched = [p for p in positions if int(p.type) == want and int(getattr(p, "magic", 0) or 0) == magic]
    if not matched:
        matched = [p for p in positions if int(p.type) == want]
    if not matched:
        return None
    return sorted(matched, key=lambda p: int(p.time), reverse=True)[0]


def market_order(
    *,
    side: str,
    lot: float,
    sl: float,
    symbol: str | None = None,
    mt5_path: str | None = None,
    deviation: int = 40,
) -> dict[str, Any]:
    """
    Market BUY/SELL on DEMO only. SL wajib. No TP (runner).
    Success = retcode DONE **and** position visible in MT5.
    """
    if sl is None:
        raise ValueError("SL wajib — order ditolak.")
    if lot <= 0:
        raise ValueError("lot invalid")

    init_mt5(mt5_path)
    try:
        mt5 = _import_mt5()
        acc = assert_demo_account(mt5)
        sym = symbol or resolve_symbol(SYMBOL_CANDIDATES)
        info = mt5.symbol_info(sym)
        if info is None:
            raise RuntimeError(f"symbol_info missing for {sym}")
        if not info.visible:
            mt5.symbol_select(sym, True)
        tick = mt5.symbol_info_tick(sym)
        if tick is None:
            raise RuntimeError("tick missing")

        order_type = mt5.ORDER_TYPE_BUY if side == "BUY" else mt5.ORDER_TYPE_SELL
        price = float(tick.ask) if side == "BUY" else float(tick.bid)
        spread = estimate_spread_usd({"bid": tick.bid, "ask": tick.ask}, DEFAULT_SPREAD_USD)
        sl_n = _normalize_sl(mt5, info, side, price, float(sl))

        # volume step check
        step = float(getattr(info, "volume_step", 0.01) or 0.01)
        vmin = float(getattr(info, "volume_min", 0.01) or 0.01)
        lot = max(vmin, round(float(lot) / step) * step)

        last_fail: dict[str, Any] = {}
        result = None
        request: dict[str, Any] = {}
        for filling in _filling_modes(mt5, info):
            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": sym,
                "volume": float(lot),
                "type": order_type,
                "price": price,
                "sl": float(sl_n),
                "deviation": int(deviation),
                "magic": 260910,
                "comment": "XAU Copilot Agent v1",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": filling,
            }
            result = mt5.order_send(request)
            if result is None:
                last_fail = {"retcode": None, "comment": str(mt5.last_error()), "request": request}
                continue
            if result.retcode == mt5.TRADE_RETCODE_DONE:
                break
            last_fail = {
                "retcode": int(result.retcode),
                "comment": str(result.comment),
                "request": dict(request),
                "last_error": mt5.last_error(),
            }
            result = None

        if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
            return {
                "ok": False,
                "retcode": last_fail.get("retcode"),
                "comment": last_fail.get("comment") or str(mt5.last_error()),
                "account": acc,
                "request": last_fail.get("request") or request,
                "last_error": last_fail.get("last_error") or mt5.last_error(),
            }

        # Verify real position (jangan percaya retcode doang)
        import time

        pos = None
        for _ in range(8):
            time.sleep(0.25)
            pos = _find_position(mt5, sym, side)
            if pos is not None:
                break

        if pos is None:
            return {
                "ok": False,
                "retcode": int(result.retcode),
                "comment": (
                    "order_send DONE tapi posisi tidak muncul di MT5. "
                    "Cek AutoTrading, Algo Trading, dan tab Experts/Journal."
                ),
                "deal": int(getattr(result, "deal", 0) or 0),
                "order": int(getattr(result, "order", 0) or 0),
                "account": acc,
                "request": request,
                "result_comment": str(result.comment),
            }

        fill = float(pos.price_open)
        pos_sl = float(pos.sl) if pos.sl else float(sl_n)
        slip = abs(fill - price)
        ticket = int(pos.ticket)
        if ticket <= 0:
            return {
                "ok": False,
                "comment": "position ticket invalid",
                "account": acc,
                "request": request,
            }

        return {
            "ok": True,
            "retcode": int(result.retcode),
            "ticket": ticket,
            "deal": int(getattr(result, "deal", 0) or 0),
            "order": int(getattr(result, "order", 0) or 0),
            "symbol": sym,
            "side": side,
            "lot": float(pos.volume),
            "entry_price": fill,
            "sl": pos_sl,
            "sl_requested": float(sl),
            "sl_normalized": float(sl_n),
            "bid": float(tick.bid),
            "ask": float(tick.ask),
            "spread_usd": spread,
            "slippage_points": slip,
            "account": acc,
            "comment": str(result.comment),
        }
    finally:
        shutdown_mt5()


def close_position_by_ticket(
    ticket: int,
    *,
    symbol: str | None = None,
    mt5_path: str | None = None,
    deviation: int = 40,
    volume: float | None = None,
) -> dict[str, Any]:
    """Close a position (full or partial). SL hits handled by broker."""
    init_mt5(mt5_path)
    try:
        mt5 = _import_mt5()
        assert_demo_account(mt5)
        positions = mt5.positions_get(ticket=ticket)
        if not positions:
            sym = symbol or resolve_symbol(SYMBOL_CANDIDATES)
            positions = mt5.positions_get(symbol=sym) or []
            positions = [p for p in positions if int(p.ticket) == int(ticket)]
        if not positions:
            return {"ok": False, "comment": f"position ticket={ticket} not found"}
        pos = positions[0]
        sym = pos.symbol
        info = mt5.symbol_info(sym)
        tick = mt5.symbol_info_tick(sym)
        vol = float(volume) if volume is not None else float(pos.volume)
        step = float(getattr(info, "volume_step", 0.01) or 0.01)
        vmin = float(getattr(info, "volume_min", 0.01) or 0.01)
        vol = max(vmin, min(float(pos.volume), round(vol / step) * step))
        if pos.type == mt5.POSITION_TYPE_BUY:
            order_type = mt5.ORDER_TYPE_SELL
            price = float(tick.bid)
        else:
            order_type = mt5.ORDER_TYPE_BUY
            price = float(tick.ask)

        last = None
        for filling in _filling_modes(mt5, info):
            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": sym,
                "volume": float(vol),
                "type": order_type,
                "position": int(pos.ticket),
                "price": price,
                "deviation": int(deviation),
                "magic": 260910,
                "comment": "XAU Copilot exit",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": filling,
            }
            result = mt5.order_send(request)
            last = result
            if result and result.retcode == mt5.TRADE_RETCODE_DONE:
                return {
                    "ok": True,
                    "retcode": int(result.retcode),
                    "exit_price": float(result.price) if result.price else price,
                    "volume_closed": float(vol),
                    "bid": float(tick.bid),
                    "ask": float(tick.ask),
                    "spread_usd": float(tick.ask) - float(tick.bid),
                    "comment": str(result.comment),
                }
        return {
            "ok": False,
            "retcode": getattr(last, "retcode", None),
            "exit_price": price,
            "bid": float(tick.bid),
            "ask": float(tick.ask),
            "spread_usd": float(tick.ask) - float(tick.bid),
            "comment": getattr(last, "comment", str(mt5.last_error())),
        }
    finally:
        shutdown_mt5()


def get_account_balance(mt5_path: str | None = None) -> dict[str, Any]:
    init_mt5(mt5_path)
    try:
        mt5 = _import_mt5()
        acc = assert_demo_account(mt5)
        return acc
    finally:
        shutdown_mt5()


def sync_open_from_mt5(mt5_path: str | None = None) -> list[dict[str, Any]]:
    init_mt5(mt5_path)
    try:
        mt5 = _import_mt5()
        assert_demo_account(mt5)
        sym = resolve_symbol(SYMBOL_CANDIDATES)
        positions = mt5.positions_get(symbol=sym) or []
        out = []
        for p in positions:
            out.append(
                {
                    "ticket": int(p.ticket),
                    "side": "BUY" if p.type == mt5.POSITION_TYPE_BUY else "SELL",
                    "lot": float(p.volume),
                    "entry_price": float(p.price_open),
                    "sl": float(p.sl) if p.sl else None,
                    "profit": float(p.profit),
                    "magic": int(getattr(p, "magic", 0) or 0),
                }
            )
        return out
    finally:
        shutdown_mt5()

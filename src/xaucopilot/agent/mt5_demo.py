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
        # Unknown — refuse to be safe unless explicitly demo-like balance label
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
        }
    finally:
        shutdown_mt5()


def market_order(
    *,
    side: str,
    lot: float,
    sl: float,
    symbol: str | None = None,
    mt5_path: str | None = None,
    deviation: int = 30,
) -> dict[str, Any]:
    """
    Market BUY/SELL on DEMO only. SL wajib. No TP (runner).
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

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": sym,
            "volume": float(lot),
            "type": order_type,
            "price": price,
            "sl": float(sl),
            "tp": 0.0,
            "deviation": int(deviation),
            "magic": 260910,
            "comment": "XAU Copilot Agent v1",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        # Try IOC then FOK then RETURN
        result = mt5.order_send(request)
        if result is None:
            raise RuntimeError(f"order_send None: {mt5.last_error()}")
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            # retry filling mode
            for filling in (mt5.ORDER_FILLING_FOK, mt5.ORDER_FILLING_RETURN):
                request["type_filling"] = filling
                result = mt5.order_send(request)
                if result and result.retcode == mt5.TRADE_RETCODE_DONE:
                    break
        if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
            return {
                "ok": False,
                "retcode": getattr(result, "retcode", None),
                "comment": getattr(result, "comment", str(mt5.last_error())),
                "account": acc,
                "request": request,
            }

        fill = float(result.price) if result.price else price
        slip = abs(fill - price)
        return {
            "ok": True,
            "retcode": result.retcode,
            "ticket": int(result.order) if result.order else int(getattr(result, "deal", 0) or 0),
            "deal": int(getattr(result, "deal", 0) or 0),
            "symbol": sym,
            "side": side,
            "lot": float(lot),
            "entry_price": fill,
            "sl": float(sl),
            "bid": float(tick.bid),
            "ask": float(tick.ask),
            "spread_usd": spread,
            "slippage_points": slip,
            "account": acc,
            "comment": result.comment,
        }
    finally:
        shutdown_mt5()


def close_position_by_ticket(
    ticket: int,
    *,
    symbol: str | None = None,
    mt5_path: str | None = None,
    deviation: int = 30,
) -> dict[str, Any]:
    """Close a position (for thesis flatten). SL hits handled by broker."""
    init_mt5(mt5_path)
    try:
        mt5 = _import_mt5()
        assert_demo_account(mt5)
        positions = mt5.positions_get(ticket=ticket)
        if not positions:
            # try all positions for symbol
            sym = symbol or resolve_symbol(SYMBOL_CANDIDATES)
            positions = mt5.positions_get(symbol=sym) or []
            positions = [p for p in positions if int(p.ticket) == int(ticket)]
        if not positions:
            return {"ok": False, "comment": f"position ticket={ticket} not found"}
        pos = positions[0]
        sym = pos.symbol
        tick = mt5.symbol_info_tick(sym)
        if pos.type == mt5.POSITION_TYPE_BUY:
            order_type = mt5.ORDER_TYPE_SELL
            price = float(tick.bid)
        else:
            order_type = mt5.ORDER_TYPE_BUY
            price = float(tick.ask)
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": sym,
            "volume": float(pos.volume),
            "type": order_type,
            "position": int(pos.ticket),
            "price": price,
            "deviation": int(deviation),
            "magic": 260910,
            "comment": "XAU Copilot flatten",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        result = mt5.order_send(request)
        if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
            for filling in (mt5.ORDER_FILLING_FOK, mt5.ORDER_FILLING_RETURN):
                request["type_filling"] = filling
                result = mt5.order_send(request)
                if result and result.retcode == mt5.TRADE_RETCODE_DONE:
                    break
        ok = bool(result and result.retcode == mt5.TRADE_RETCODE_DONE)
        return {
            "ok": ok,
            "retcode": getattr(result, "retcode", None),
            "exit_price": float(result.price) if result and result.price else price,
            "bid": float(tick.bid),
            "ask": float(tick.ask),
            "spread_usd": float(tick.ask) - float(tick.bid),
            "comment": getattr(result, "comment", ""),
        }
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
                }
            )
        return out
    finally:
        shutdown_mt5()

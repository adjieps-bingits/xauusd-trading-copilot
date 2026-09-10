"""Human-readable automated trade journal (SPV format)."""

from __future__ import annotations

import json
from typing import Any


def format_trade_journal(t: dict[str, Any]) -> str:
    reasons = t.get("reasons_entry_json")
    if isinstance(reasons, str):
        try:
            reasons = json.loads(reasons)
        except json.JSONDecodeError:
            reasons = [reasons]
    reasons = reasons or []

    uid = t.get("trade_uid") or f"T{t.get('id')}"
    lines = [
        "================================================",
        "TRADE JOURNAL AUTOMATED — EXECUTION AGENT",
        "================================================",
        f"TRADE ID:     {uid}",
        f"DB ID:        {t.get('id')}",
        f"ACCOUNT:      {t.get('account_mode')}",
        f"TIME OPEN:    {t.get('entry_ts_wib')}",
        f"SYMBOL:       {t.get('symbol')}",
        f"MODE:         SCALPING",
        f"DIRECTION:    {t.get('side')}",
        f"LOT:          {t.get('lot')}",
        "",
        f"ENTRY:        {t.get('entry_price')}",
        f"BID ENTRY:    {t.get('bid_entry')}",
        f"ASK ENTRY:    {t.get('ask_entry')}",
        f"SL:           {t.get('sl_price')}",
        f"TP:           {t.get('tp_logic') or 'RUNNER'}",
        f"SPREAD ENTRY: {t.get('spread_entry_usd')} USD",
        f"COMMISSION:   {t.get('commission_usd')}",
        f"SLIPPAGE:     {t.get('slippage_points')} pts / {t.get('slippage_usd')} USD",
        "",
        "---------------------",
        "MARKET CONDITION",
        f"H4:           {t.get('h4_entry')}",
        f"H1:           {t.get('h1_entry')}",
        f"M15:          {t.get('m15_entry')}",
        f"M5:           {t.get('m5_entry')}",
        f"SETUP SCORE:  {t.get('setup_score_entry')}/100",
        f"BIAS:         {t.get('bias_entry')}",
        "",
        "REASON:",
    ]
    for r in reasons:
        lines.append(f"  ✓ {r}")
    lines += [
        "",
        "---------------------",
        "MANAGEMENT",
        f"STATE:        {t.get('management_state') or 'HOLD'}",
        f"H1 WARNING:   {t.get('h1_warning_flag') or 'NO'}",
        "ADD:          NO (guardrail)",
        "",
        "---------------------",
        "EXIT",
        f"EXIT TIME:    {t.get('exit_ts_wib')}",
        f"EXIT PRICE:   {t.get('exit_price')}",
        f"BID EXIT:     {t.get('bid_exit')}",
        f"ASK EXIT:     {t.get('ask_exit')}",
        f"SPREAD EXIT:  {t.get('spread_exit_usd')} USD",
        f"EXIT TYPE:    {t.get('exit_reason')}",
        "",
        f"GROSS RESULT: {t.get('result_gross_usd')} USD  |  R_gross={t.get('result_gross_r')}",
        f"NET RESULT:   {t.get('result_net_usd')} USD  |  R_net={t.get('result_net_r')}",
        f"COST TOTAL:   {t.get('cost_usd_total')} USD",
        f"MFE_R / MAE_R:{t.get('mfe_r')} / {t.get('mae_r')}",
        "",
        "---------------------",
        "POST ANALYSIS",
        f"CATEGORY:     {t.get('post_category')}",
        f"AI REVIEW:    {t.get('post_review_text')}",
        "",
        f"SNAPSHOT ENTRY: {t.get('snapshot_entry_path')}",
        f"SNAPSHOT EXIT:  {t.get('snapshot_exit_path')}",
        "================================================",
    ]
    return "\n".join(lines)

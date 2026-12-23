import React, { useState } from "react";
import { ShieldAlert, Play, Square, CheckCircle2, Clock } from "lucide-react";
import { CandleChart, type ChartPriceLine } from "./CandleChart";
import {
  buildOpportunityId,
  canOpenTrade,
  DAILY_OPEN_CAP,
} from "../engine/lifecycle";
import { favorablePoints, pointsToPrice } from "../engine/exitEngine";
import type {
  DecisionResult,
  ExitPersonality,
  Frames,
  LifecycleState,
  SimTrade,
  Timeframe,
} from "../engine/types";

interface ActionCardTabProps {
  frames: Frames;
  decision: DecisionResult;
  personality: ExitPersonality;
  lifecycle: LifecycleState;
  openTrade: SimTrade | null;
  recentTrades: SimTrade[];
  onOpenPaperTrade: (side: "BUY" | "SELL", entry: number, sl: number, oppId: string) => void;
  onClosePaperTrade: (reason: string) => void;
}

export const ActionCardTab: React.FC<ActionCardTabProps> = ({
  frames,
  decision,
  personality,
  lifecycle,
  openTrade,
  recentTrades,
  onOpenPaperTrade,
  onClosePaperTrade,
}) => {
  const [tf, setTf] = useState<Timeframe>("M15");

  const side =
    decision.action === "BUY_PLAN"
      ? "BUY"
      : decision.action === "SELL_PLAN"
        ? "SELL"
        : decision.bias === "BULLISH"
          ? "BUY"
          : "SELL";

  const oppId = buildOpportunityId(side, decision.zone.lo, decision.zone.hi);
  const gate = canOpenTrade(lifecycle, oppId, decision.price);

  const badgeClass =
    decision.action === "BUY_PLAN"
      ? "badge badge-buy"
      : decision.action === "SELL_PLAN"
        ? "badge badge-sell"
        : decision.action === "HOLD"
          ? "badge badge-hold"
          : "badge badge-wait";

  const priceLines: ChartPriceLine[] = [];
  if (decision.zone.lo !== null) {
    priceLines.push({
      price: decision.zone.lo,
      color: "#3b82f6",
      title: "Zone Lo",
    });
  }
  if (decision.zone.hi !== null) {
    priceLines.push({
      price: decision.zone.hi,
      color: "#3b82f6",
      title: "Zone Hi",
    });
  }
  if (decision.zone.invalid !== null) {
    priceLines.push({
      price: decision.zone.invalid,
      color: "#ef4444",
      title: "Invalid",
    });
  }
  if (openTrade) {
    priceLines.push({
      price: openTrade.entryPrice,
      color: "#f59e0b",
      title: `Entry ${openTrade.side}`,
      lineStyle: 0,
    });
    priceLines.push({
      price: openTrade.slPrice,
      color: "#ef4444",
      title: "SL",
      lineStyle: 0,
    });
    const tpPrice =
      openTrade.side === "BUY"
        ? openTrade.entryPrice + pointsToPrice(openTrade.tpPoints)
        : openTrade.entryPrice - pointsToPrice(openTrade.tpPoints);
    priceLines.push({
      price: tpPrice,
      color: "#10b981",
      title: `TP +${openTrade.tpPoints}p`,
      lineStyle: 0,
    });
  }

  const canSimOpen =
    !openTrade &&
    decision.price !== null &&
    gate.allowed &&
    (decision.action === "BUY_PLAN" || decision.action === "SELL_PLAN");

  const handleOpenClick = () => {
    if (!decision.price) return;
    const entry = decision.price;
    const fallbackSl =
      side === "BUY" ? entry - 2.5 : entry + 2.5;
    const sl = decision.zone.invalid ?? fallbackSl;
    onOpenPaperTrade(side, entry, Number(sl.toFixed(2)), oppId);
  };

  const openPts =
    openTrade && decision.price !== null
      ? favorablePoints(openTrade.side, openTrade.entryPrice, decision.price)
      : 0;

  return (
    <div className="grid-layout">
      <div className="card hero-card">
        <div className="card-header">
          <div>
            <span className="muted">KARTU AKSI LIVE (DECISION v3)</span>
            <h2 className="action-title">
              <span className={badgeClass}>{decision.labelActionId}</span>
              <span className="muted-code">({decision.action})</span>
            </h2>
          </div>
          <div className="score-box">
            <span className="score-num">{decision.setupScore}</span>
            <span className="score-den">/100</span>
          </div>
        </div>

        <div className="metrics-row">
          <div className="metric">
            <span className="metric-label">Harga</span>
            <span className="metric-val">
              {decision.price !== null ? decision.price.toFixed(2) : "—"}
            </span>
          </div>
          <div className="metric">
            <span className="metric-label">Bias H4</span>
            <span className="metric-val">{decision.bias}</span>
          </div>
          <div className="metric">
            <span className="metric-label">H1 Warning</span>
            <span className="metric-val">{decision.h1.warning}</span>
          </div>
          <div className="metric">
            <span className="metric-label">M15 Location</span>
            <span className="metric-val">{decision.m15.location}</span>
          </div>
        </div>

        {decision.blocksAdd && (
          <div className="alert alert-danger">
            <ShieldAlert size={16} />
            <span>JANGAN ADD risiko baru sekarang.</span>
          </div>
        )}

        <div className="two-col">
          <div>
            <h4>Kenapa:</h4>
            <ul className="clean-list">
              {decision.reasonsId.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          </div>
          <div>
            <h4>Rencana / Syarat:</h4>
            <ul className="clean-list">
              {decision.planId.map((p, i) => (
                <li key={i}>{p}</li>
              ))}
            </ul>
          </div>
        </div>

        <div className="score-breakdown">
          <span>H4: {decision.scoreParts.h4}/25</span>
          <span>H1: {decision.scoreParts.h1}/20</span>
          <span>M15: {decision.scoreParts.m15}/20</span>
          <span>M5: {decision.scoreParts.m5}/20</span>
          <span>Struct: {decision.scoreParts.structure}/10</span>
          <span>Penalty: {decision.scoreParts.penalty}</span>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h3>Chart XAUUSD ({tf})</h3>
          <div className="tf-switch">
            {(["M5", "M15", "H1", "H4"] as Timeframe[]).map((item) => (
              <button
                key={item}
                className={tf === item ? "btn btn-sm btn-primary" : "btn btn-sm"}
                onClick={() => setTf(item)}
              >
                {item}
              </button>
            ))}
          </div>
        </div>
        <CandleChart bars={frames[tf] || []} priceLines={priceLines} />
      </div>

      <div className="two-col">
        <div className="card">
          <h3>Lifecycle Gate & Exit Engine v2</h3>
          <div className="kv-list">
            <div>
              <span>Opens Hari Ini</span>
              <strong>
                {lifecycle.opensToday} / {DAILY_OPEN_CAP}
              </strong>
            </div>
            <div>
              <span>Post State</span>
              <strong>{lifecycle.postState}</strong>
            </div>
            <div>
              <span>Exit Personality</span>
              <strong>{personality.label}</strong>
            </div>
            <div>
              <span>Target TP Pencopet</span>
              <strong>+{personality.scalpPoints} poin</strong>
            </div>
          </div>
          <div className={gate.allowed ? "alert alert-ok" : "alert alert-warn"}>
            {gate.allowed ? <CheckCircle2 size={16} /> : <Clock size={16} />}
            <span>{gate.reason}</span>
          </div>
        </div>

        <div className="card">
          <h3>Paper Execution Simulator</h3>
          {openTrade ? (
            <div className="sim-open">
              <div className="kv-list">
                <div>
                  <span>Posisi Aktif</span>
                  <strong>
                    {openTrade.side} @ {openTrade.entryPrice.toFixed(2)}
                  </strong>
                </div>
                <div>
                  <span>Stop Loss</span>
                  <strong>{openTrade.slPrice.toFixed(2)}</strong>
                </div>
                <div>
                  <span>Progress TP Pencopet</span>
                  <strong>
                    {openPts >= 0 ? "+" : ""}
                    {openPts.toFixed(0)} / {openTrade.tpPoints} poin
                  </strong>
                </div>
              </div>
              <button
                className="btn btn-danger"
                onClick={() => onClosePaperTrade("MANUAL")}
              >
                <Square size={14} /> Close Manual
              </button>
            </div>
          ) : (
            <div className="sim-flat">
              <p className="muted">
                Eksekusi hanya diizinkan saat Decision = BUY_PLAN / SELL_PLAN dan
                Lifecycle Gate terbuka.
              </p>
              <button
                className="btn btn-primary"
                disabled={!canSimOpen}
                onClick={handleOpenClick}
              >
                <Play size={14} />{" "}
                {canSimOpen
                  ? `Open Paper ${side} (0.01 lot)`
                  : "Menunggu BUY_PLAN / SELL_PLAN"}
              </button>
            </div>
          )}

          {recentTrades.length > 0 && (
            <div className="mini-trades">
              <h4>Riwayat Paper Terakhir</h4>
              {recentTrades.slice(0, 4).map((t) => (
                <div key={t.id} className="mini-trade-row">
                  <span>
                    {t.side} {t.entryPrice.toFixed(2)} →{" "}
                    {t.exitPrice?.toFixed(2) ?? "-"}
                  </span>
                  <span
                    className={
                      (t.netPoints || 0) >= 0 ? "text-green" : "text-red"
                    }
                  >
                    {(t.netPoints || 0) >= 0 ? "+" : ""}
                    {(t.netPoints || 0).toFixed(0)}p ({t.exitReason})
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

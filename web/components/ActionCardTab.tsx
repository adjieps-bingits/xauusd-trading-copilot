import React, { useState } from "react";
import {
  ShieldAlert,
  Play,
  Square,
  CheckCircle2,
  Clock,
  Sliders,
  Compass,
  Link2,
} from "lucide-react";
import { CandleChart, type ChartPriceLine } from "./CandleChart";
import { OpenPositionCard } from "./OpenPositionCard";
import { LiveChatbotPanel } from "./LiveChatbotPanel";
import {
  buildOpportunityId,
  canOpenTrade,
  DAILY_OPEN_CAP,
} from "../engine/lifecycle";
import { favorablePoints, pointsToPrice } from "../engine/exitEngine";
import type {
  ChatMessage,
  CustomStrategyConfig,
  DecisionAction,
  DecisionResult,
  ExitPersonality,
  Frames,
  HarmonicPatternResult,
  LifecycleState,
  LiveSourceMode,
  OpenPosition,
  OpenPositionAnalysis,
  SimTrade,
  StrategyEvaluation,
  StrategyId,
  Timeframe,
} from "../engine/types";

interface ActionCardTabProps {
  frames: Frames;
  decision: DecisionResult;
  personality: ExitPersonality;
  lifecycle: LifecycleState;
  openTrade: SimTrade | null;
  recentTrades: SimTrade[];
  onOpenPaperTrade: (
    side: "BUY" | "SELL",
    entry: number,
    sl: number,
    oppId: string
  ) => void;
  onClosePaperTrade: (reason: string) => void;

  sourceMode: LiveSourceMode;
  sourceLabel: string;
  lastUpdatedWib: string;
  selectedStrategy: StrategyId;
  onSelectStrategy: (id: StrategyId) => void;
  evaluations: Record<StrategyId, StrategyEvaluation>;
  harmonicScan: {
    best: HarmonicPatternResult;
    byTf: { M5: HarmonicPatternResult; M15: HarmonicPatternResult };
  };
  customConfig: CustomStrategyConfig;
  onUpdateCustomConfig: (next: CustomStrategyConfig) => void;

  openPosition: OpenPosition | null;
  openPositionAnalysis: OpenPositionAnalysis | null;
  onSaveOpenPosition: (pos: OpenPosition) => void;
  onCloseOpenPosition: () => void;
  onSyncPaperToOpenPosition: () => void;

  chatMessages: ChatMessage[];
  chatLoading: boolean;
  chatError: string | null;
  onSendChat: (text: string) => void;
  onClearChat: () => void;
  onCopyLiveReport: () => Promise<boolean>;
}

const STRATEGY_ORDER: Array<{ id: StrategyId; shortLabel: string }> = [
  { id: "V3_SCALP", shortLabel: "V3 Core Scalp" },
  { id: "HARMONIC_SCALP", shortLabel: "Harmonic XABCD" },
  { id: "INTRADAY_SWING", shortLabel: "Intraday Swing" },
  { id: "CUSTOM", shortLabel: "Custom Strategy" },
];

function actionBadgeClass(action: DecisionAction): string {
  if (action === "BUY_PLAN") return "badge badge-buy";
  if (action === "SELL_PLAN") return "badge badge-sell";
  if (action === "HOLD") return "badge badge-hold";
  return "badge badge-wait";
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
  sourceMode,
  lastUpdatedWib,
  selectedStrategy,
  onSelectStrategy,
  evaluations,
  harmonicScan,
  customConfig,
  onUpdateCustomConfig,
  openPosition,
  openPositionAnalysis,
  onSaveOpenPosition,
  onCloseOpenPosition,
  onSyncPaperToOpenPosition,
  chatMessages,
  chatLoading,
  chatError,
  onSendChat,
  onClearChat,
  onCopyLiveReport,
}) => {
  const [tf, setTf] = useState<Timeframe>("M15");

  const activeEval = evaluations[selectedStrategy] ?? evaluations.V3_SCALP;

  const coreSide =
    decision.action === "BUY_PLAN"
      ? "BUY"
      : decision.action === "SELL_PLAN"
        ? "SELL"
        : decision.bias === "BULLISH"
          ? "BUY"
          : "SELL";

  const oppId = buildOpportunityId(coreSide, decision.zone.lo, decision.zone.hi);
  const gate = canOpenTrade(lifecycle, oppId, decision.price);

  const priceLines: ChartPriceLine[] = [];

  if (activeEval.entryZone.lo !== null) {
    priceLines.push({
      price: activeEval.entryZone.lo,
      color: "#3b82f6",
      title: `${selectedStrategy === "V3_SCALP" ? "Zone" : "Entry"} Lo`,
    });
  }
  if (activeEval.entryZone.hi !== null) {
    priceLines.push({
      price: activeEval.entryZone.hi,
      color: "#3b82f6",
      title: `${selectedStrategy === "V3_SCALP" ? "Zone" : "Entry"} Hi`,
    });
  }
  if (activeEval.sl !== null) {
    priceLines.push({
      price: activeEval.sl,
      color: "#ef4444",
      title: selectedStrategy === "V3_SCALP" ? "Invalid / SL" : "Strat SL",
    });
  }
  if (activeEval.tp !== null) {
    priceLines.push({
      price: activeEval.tp,
      color: "#10b981",
      title: activeEval.tp2 ? "Strat TP1" : "Strat TP",
    });
  }
  if (activeEval.tp2 !== null && activeEval.tp2 !== undefined) {
    priceLines.push({
      price: activeEval.tp2,
      color: "#34d399",
      title: "Strat TP2",
    });
  }
  if (activeEval.prz) {
    priceLines.push({
      price: activeEval.prz.lo,
      color: "#a855f7",
      title: "PRZ Lo",
      lineStyle: 1,
    });
    priceLines.push({
      price: activeEval.prz.hi,
      color: "#a855f7",
      title: "PRZ Hi",
      lineStyle: 1,
    });
  }

  if (openPosition) {
    priceLines.push({
      price: openPosition.entryPrice,
      color: "#f59e0b",
      title: `Pos ${openPosition.side}`,
      lineStyle: 0,
    });
    if (openPosition.slPrice !== null) {
      priceLines.push({
        price: openPosition.slPrice,
        color: "#f87171",
        title: "Pos SL",
        lineStyle: 0,
      });
    }
    if (openPosition.tpPrice !== null) {
      priceLines.push({
        price: openPosition.tpPrice,
        color: "#22c55e",
        title: "Pos TP",
        lineStyle: 0,
      });
    }
  }

  if (openTrade) {
    priceLines.push({
      price: openTrade.entryPrice,
      color: "#fbbf24",
      title: `Paper ${openTrade.side}`,
      lineStyle: 0,
    });
    priceLines.push({
      price: openTrade.slPrice,
      color: "#ef4444",
      title: "Paper SL",
      lineStyle: 0,
    });
    const tpPrice =
      openTrade.side === "BUY"
        ? openTrade.entryPrice + pointsToPrice(openTrade.tpPoints)
        : openTrade.entryPrice - pointsToPrice(openTrade.tpPoints);
    priceLines.push({
      price: tpPrice,
      color: "#10b981",
      title: `Paper TP +${openTrade.tpPoints}p`,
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
    const fallbackSl = coreSide === "BUY" ? entry - 2.5 : entry + 2.5;
    const sl = decision.zone.invalid ?? fallbackSl;
    onOpenPaperTrade(coreSide, entry, Number(sl.toFixed(2)), oppId);
  };

  const openPts =
    openTrade && decision.price !== null
      ? favorablePoints(openTrade.side, openTrade.entryPrice, decision.price)
      : 0;

  return (
    <div className="grid-layout">
      <div className="strategy-tabs" role="tablist" aria-label="Strategy Selector">
        {STRATEGY_ORDER.map((item) => {
          const ev = evaluations[item.id];
          const isActive = selectedStrategy === item.id;
          return (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={isActive}
              className={isActive ? "strategy-pill active" : "strategy-pill"}
              onClick={() => onSelectStrategy(item.id)}
              data-testid={`strategy-tab-${item.id}`}
            >
              <span className="strategy-pill-title">{item.shortLabel}</span>
              <span className="strategy-pill-meta">
                {ev.action} · {ev.confidenceScore}/100
              </span>
            </button>
          );
        })}
      </div>

      <div className="command-center-grid">
        <div className="command-main">
          <div className="card hero-card" data-testid="strategy-hero-card">
            <div className="card-header">
              <div>
                <span className="muted">
                  LIVE COMMAND CENTER · {activeEval.strategyLabel.toUpperCase()} ·{" "}
                  [{sourceMode}] {lastUpdatedWib}
                </span>
                <h2 className="action-title">
                  <span className={actionBadgeClass(activeEval.action)}>
                    {activeEval.labelActionId}
                  </span>
                  <span className="muted-code">
                    ({activeEval.action} · {activeEval.mode})
                  </span>
                </h2>
              </div>
              <div className="score-box">
                <span className="score-num">{activeEval.confidenceScore}</span>
                <span className="score-den">/100</span>
              </div>
            </div>

            <div className="metrics-row">
              <div className="metric">
                <span className="metric-label">Harga Live</span>
                <span className="metric-val">
                  {activeEval.entryPrice !== null
                    ? activeEval.entryPrice.toFixed(2)
                    : "—"}
                </span>
              </div>
              <div className="metric">
                <span className="metric-label">Bias / Arah</span>
                <span className="metric-val">{activeEval.bias}</span>
              </div>
              <div className="metric">
                <span className="metric-label">SL Strategi</span>
                <span className="metric-val">
                  {activeEval.sl !== null ? activeEval.sl.toFixed(2) : "—"}
                </span>
              </div>
              <div className="metric">
                <span className="metric-label">
                  {activeEval.tp2 ? "TP1 / TP2" : "TP Strategi"}
                </span>
                <span className="metric-val">
                  {activeEval.tp !== null
                    ? activeEval.tp2
                      ? `${activeEval.tp.toFixed(2)} / ${activeEval.tp2.toFixed(2)}`
                      : activeEval.tp.toFixed(2)
                    : "—"}
                </span>
              </div>
            </div>

            {decision.blocksAdd && selectedStrategy === "V3_SCALP" && (
              <div className="alert alert-danger">
                <ShieldAlert size={16} />
                <span>JANGAN ADD risiko baru sekarang.</span>
              </div>
            )}

            <div className="two-col">
              <div>
                <h4>Kenapa:</h4>
                <ul className="clean-list">
                  {activeEval.reasonsId.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              </div>
              <div>
                <h4>Rencana / Syarat:</h4>
                <ul className="clean-list">
                  {activeEval.planId.map((p, i) => (
                    <li key={i}>{p}</li>
                  ))}
                </ul>
              </div>
            </div>

            {selectedStrategy === "V3_SCALP" && (
              <div className="score-breakdown">
                <span>H4: {decision.scoreParts.h4}/25</span>
                <span>H1: {decision.scoreParts.h1}/20</span>
                <span>M15: {decision.scoreParts.m15}/20</span>
                <span>M5: {decision.scoreParts.m5}/20</span>
                <span>Struct: {decision.scoreParts.structure}/10</span>
                <span>Penalty: {decision.scoreParts.penalty}</span>
              </div>
            )}

            {(selectedStrategy === "HARMONIC_SCALP" ||
              harmonicScan.best.detected) && (
              <div
                className="harmonic-box"
                data-testid="harmonic-scanner-summary"
              >
                <div className="harmonic-box-head">
                  <strong>
                    <Compass size={14} style={{ verticalAlign: "middle" }} />{" "}
                    Harmonic Scanner (M5 & M15)
                  </strong>
                  <span className="muted">
                    M15: {harmonicScan.byTf.M15.patternName ?? "None"} · M5:{" "}
                    {harmonicScan.byTf.M5.patternName ?? "None"}
                  </span>
                </div>
                {harmonicScan.best.detected && harmonicScan.best.points ? (
                  <div className="harmonic-details">
                    <div className="harmonic-points">
                      {harmonicScan.best.points.X && (
                        <span>
                          X: {harmonicScan.best.points.X.price.toFixed(2)}
                        </span>
                      )}
                      <span>
                        A: {harmonicScan.best.points.A.price.toFixed(2)}
                      </span>
                      <span>
                        B: {harmonicScan.best.points.B.price.toFixed(2)}
                      </span>
                      <span>
                        C: {harmonicScan.best.points.C.price.toFixed(2)}
                      </span>
                      <span>
                        D: {harmonicScan.best.points.D.price.toFixed(2)}
                      </span>
                    </div>
                    <div className="harmonic-ratios">
                      <span>
                        PRZ:{" "}
                        <strong>
                          {harmonicScan.best.przLo?.toFixed(2)}–
                          {harmonicScan.best.przHi?.toFixed(2)}
                        </strong>
                      </span>
                      {harmonicScan.best.ratios?.bXa !== null &&
                        harmonicScan.best.ratios?.bXa !== undefined && (
                          <span>B/XA: {harmonicScan.best.ratios.bXa}</span>
                        )}
                      {harmonicScan.best.ratios && (
                        <span>C/AB: {harmonicScan.best.ratios.cAb}</span>
                      )}
                      {harmonicScan.best.ratios?.dXa !== null &&
                        harmonicScan.best.ratios?.dXa !== undefined && (
                          <span>D/XA: {harmonicScan.best.ratios.dXa}</span>
                        )}
                      {harmonicScan.best.ratios && (
                        <span>D/BC: {harmonicScan.best.ratios.dBc}</span>
                      )}
                      <span>
                        H4 Align:{" "}
                        <strong>
                          {harmonicScan.best.h4Aligned ? "YA" : "TIDAK"}
                        </strong>
                      </span>
                    </div>
                  </div>
                ) : (
                  <p className="muted" style={{ margin: "6px 0 0" }}>
                    {harmonicScan.best.reason}
                  </p>
                )}
              </div>
            )}

            {selectedStrategy === "CUSTOM" && (
              <div
                className="custom-builder-box"
                data-testid="custom-strategy-builder"
              >
                <h4>
                  <Sliders size={14} style={{ verticalAlign: "middle" }} />{" "}
                  Custom Strategy Builder (Tersimpan Otomatis)
                </h4>
                <div className="pos-form-grid">
                  <label>
                    Nama Strategi
                    <input
                      type="text"
                      value={customConfig.name}
                      onChange={(e) =>
                        onUpdateCustomConfig({
                          ...customConfig,
                          name: e.target.value,
                        })
                      }
                      data-testid="custom-strat-name"
                    />
                  </label>
                  <label>
                    Timeframe Trigger
                    <select
                      value={customConfig.triggerTf}
                      onChange={(e) =>
                        onUpdateCustomConfig({
                          ...customConfig,
                          triggerTf: e.target.value as "M5" | "M15" | "H1",
                        })
                      }
                    >
                      <option value="M5">M5</option>
                      <option value="M15">M15</option>
                      <option value="H1">H1</option>
                    </select>
                  </label>
                  <label>
                    Mode Eksekusi
                    <select
                      value={customConfig.mode}
                      onChange={(e) =>
                        onUpdateCustomConfig({
                          ...customConfig,
                          mode: e.target.value as "SCALP" | "INTRADAY",
                        })
                      }
                    >
                      <option value="SCALP">SCALP</option>
                      <option value="INTRADAY">INTRADAY</option>
                    </select>
                  </label>
                  <label>
                    Target TP (poin)
                    <input
                      type="number"
                      min={50}
                      max={2000}
                      step={10}
                      value={customConfig.tpPoints}
                      onChange={(e) =>
                        onUpdateCustomConfig({
                          ...customConfig,
                          tpPoints: Number(e.target.value) || 150,
                        })
                      }
                      data-testid="custom-strat-tp"
                    />
                  </label>
                  <label>
                    Default SL (poin)
                    <input
                      type="number"
                      min={50}
                      max={2000}
                      step={10}
                      value={customConfig.slPoints}
                      onChange={(e) =>
                        onUpdateCustomConfig({
                          ...customConfig,
                          slPoints: Number(e.target.value) || 250,
                        })
                      }
                    />
                  </label>
                  <label>
                    Catatan Aturan Pribadi
                    <input
                      type="text"
                      value={customConfig.notes}
                      onChange={(e) =>
                        onUpdateCustomConfig({
                          ...customConfig,
                          notes: e.target.value,
                        })
                      }
                    />
                  </label>
                </div>
                <div className="btn-row">
                  <label className="checkbox-row">
                    <input
                      type="checkbox"
                      checked={customConfig.requireH4Align}
                      onChange={(e) =>
                        onUpdateCustomConfig({
                          ...customConfig,
                          requireH4Align: e.target.checked,
                        })
                      }
                    />
                    Wajib searah H4 Thesis
                  </label>
                  <label className="checkbox-row">
                    <input
                      type="checkbox"
                      checked={customConfig.useHarmonic}
                      onChange={(e) =>
                        onUpdateCustomConfig({
                          ...customConfig,
                          useHarmonic: e.target.checked,
                        })
                      }
                    />
                    Aktifkan filter Harmonic XABCD
                  </label>
                </div>
              </div>
            )}
          </div>

          <div className="card">
            <div className="card-header">
              <h3>Chart XAUUSD ({tf})</h3>
              <div className="tf-switch">
                {(["M5", "M15", "H1", "H4"] as Timeframe[]).map((item) => (
                  <button
                    key={item}
                    type="button"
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

          <OpenPositionCard
            openPosition={openPosition}
            analysis={openPositionAnalysis}
            paperOpenTrade={openTrade}
            currentPrice={decision.price}
            onSavePosition={onSaveOpenPosition}
            onClosePosition={onCloseOpenPosition}
            onSyncFromPaper={onSyncPaperToOpenPosition}
          />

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
                  <div className="btn-row">
                    <button
                      type="button"
                      className="btn btn-danger"
                      onClick={() => onClosePaperTrade("MANUAL")}
                    >
                      <Square size={14} /> Close Manual
                    </button>
                    <button
                      type="button"
                      className="btn"
                      onClick={onSyncPaperToOpenPosition}
                    >
                      <Link2 size={14} /> Lacak di Open Position
                    </button>
                  </div>
                </div>
              ) : (
                <div className="sim-flat">
                  <p className="muted">
                    Eksekusi paper hanya diizinkan saat Decision v3 = BUY_PLAN /
                    SELL_PLAN dan Lifecycle Gate terbuka.
                  </p>
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={!canSimOpen}
                    onClick={handleOpenClick}
                  >
                    <Play size={14} />{" "}
                    {canSimOpen
                      ? `Open Paper ${coreSide} (0.01 lot)`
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

        <div className="command-side">
          <LiveChatbotPanel
            messages={chatMessages}
            loading={chatLoading}
            error={chatError}
            onSendMessage={onSendChat}
            onClearChat={onClearChat}
            onCopyReport={onCopyLiveReport}
          />
        </div>
      </div>
    </div>
  );
};

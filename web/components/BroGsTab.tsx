import React from "react";
import { LiveChatbotPanel } from "./LiveChatbotPanel";
import type {
  ChatMessage,
  DecisionResult,
  HarmonicPatternResult,
  LifecycleState,
  LiveSourceMode,
  MarketMapResult,
  OpenPosition,
  OpenPositionAnalysis,
  StrategyEvaluation,
  StrategyId,
} from "../engine/types";

interface BroGsTabProps {
  sourceMode: LiveSourceMode;
  sourceLabel: string;
  lastUpdatedWib: string;
  decision: DecisionResult;
  marketMap: MarketMapResult;
  lifecycle: LifecycleState;
  activeStrategyId: StrategyId;
  evaluations: Record<StrategyId, StrategyEvaluation>;
  harmonicBest: HarmonicPatternResult;
  openPosition: OpenPosition | null;
  openPositionAnalysis: OpenPositionAnalysis | null;
  messages: ChatMessage[];
  loading: boolean;
  error: string | null;
  onSendMessage: (text: string) => void;
  onClearChat: () => void;
  onCopyReport: () => Promise<boolean>;
}

export const BroGsTab: React.FC<BroGsTabProps> = ({
  sourceMode,
  sourceLabel,
  lastUpdatedWib,
  decision,
  marketMap,
  lifecycle,
  activeStrategyId,
  evaluations,
  harmonicBest,
  openPosition,
  openPositionAnalysis,
  messages,
  loading,
  error,
  onSendMessage,
  onClearChat,
  onCopyReport,
}) => {
  const activeEval = evaluations[activeStrategyId];

  return (
    <div className="grid-layout">
      <div className="card">
        <div className="card-header">
          <div>
            <span className="muted">LIVE CONTEXT YANG TERHUBUNG KE BRO GS</span>
            <h2 style={{ margin: "4px 0 0" }}>
              Ringkasan Konteks Sesi [{sourceMode}]
            </h2>
          </div>
          <span className="muted">{lastUpdatedWib}</span>
        </div>
        <div className="metrics-row">
          <div className="metric">
            <span className="metric-label">Sumber & Harga</span>
            <span className="metric-val">
              {decision.price !== null ? `$${decision.price.toFixed(2)}` : "—"}
            </span>
            <span className="muted" style={{ fontSize: "0.75rem" }}>
              {sourceLabel}
            </span>
          </div>
          <div className="metric">
            <span className="metric-label">Strategi Aktif</span>
            <span className="metric-val">{activeEval.strategyId}</span>
            <span className="muted" style={{ fontSize: "0.75rem" }}>
              {activeEval.action} ({activeEval.confidenceScore}/100)
            </span>
          </div>
          <div className="metric">
            <span className="metric-label">Harmonic Scanner</span>
            <span className="metric-val">
              {harmonicBest.detected ? harmonicBest.patternName : "Tidak ada"}
            </span>
            <span className="muted" style={{ fontSize: "0.75rem" }}>
              {harmonicBest.detected
                ? `PRZ ${harmonicBest.przLo?.toFixed(2)}–${harmonicBest.przHi?.toFixed(2)}`
                : "M5/M15 scan aktif"}
            </span>
          </div>
          <div className="metric">
            <span className="metric-label">Open Position & Gate</span>
            <span className="metric-val">
              {openPosition
                ? `${openPosition.side} (${openPositionAnalysis?.floatingPoints ?? 0}p)`
                : "FLAT"}
            </span>
            <span className="muted" style={{ fontSize: "0.75rem" }}>
              {marketMap.character.label} · {lifecycle.opensToday}/6 opens
            </span>
          </div>
        </div>
      </div>

      <LiveChatbotPanel
        messages={messages}
        loading={loading}
        error={error}
        onSendMessage={onSendMessage}
        onClearChat={onClearChat}
        onCopyReport={onCopyReport}
        compact={false}
      />
    </div>
  );
};

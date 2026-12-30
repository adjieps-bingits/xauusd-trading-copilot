import React, { useEffect, useMemo, useState } from "react";
import { Calendar, Eye, Lock, RotateCcw } from "lucide-react";
import { CandleChart, type ChartPriceLine } from "./CandleChart";
import { computeDecision } from "../engine/decisionV3";
import { buildFramesFromM5, formatWib } from "../engine/dataFeed";
import { pointsToPrice, priceToPoints } from "../engine/exitEngine";
import {
  clampCursorIdx,
  computeLabBounds,
  DEFAULT_REVEAL_BARS,
  findNearestBarIndexForWib,
  sliceLabWindow,
  stepCursorBySeconds,
  toWibDateTimeInput,
} from "../engine/labUtils";
import type { Bar, LabCase } from "../engine/types";

interface TradingLabTabProps {
  m5Bars: Bar[];
  labCases: LabCase[];
  onSaveCase: (c: LabCase) => void;
}

const REVEAL_BARS = DEFAULT_REVEAL_BARS;

function scorePlanOutcome(
  side: "BUY" | "SELL" | "WAIT",
  entry: number | null,
  sl: number | null,
  tp: number | null,
  future: Bar[]
): { result: "WIN" | "LOSS" | "TIMEOUT" | "SKIP"; points: number } {
  if (side === "WAIT" || entry === null || sl === null || tp === null) {
    return { result: "SKIP", points: 0 };
  }
  for (const b of future) {
    if (side === "BUY") {
      if (b.low <= sl) return { result: "LOSS", points: priceToPoints(sl - entry) };
      if (b.high >= tp) return { result: "WIN", points: priceToPoints(tp - entry) };
    } else {
      if (b.high >= sl) return { result: "LOSS", points: priceToPoints(entry - sl) };
      if (b.low <= tp) return { result: "WIN", points: priceToPoints(entry - tp) };
    }
  }
  const last = future[future.length - 1];
  const pts = last
    ? priceToPoints(side === "BUY" ? last.close - entry : entry - last.close)
    : 0;
  return { result: "TIMEOUT", points: pts };
}

export const TradingLabTab: React.FC<TradingLabTabProps> = ({
  m5Bars,
  labCases,
  onSaveCase,
}) => {
  const { minIdx, maxIdx } = useMemo(
    () => computeLabBounds(m5Bars.length, REVEAL_BARS),
    [m5Bars.length]
  );

  const [cursorIdx, setCursorIdx] = useState<number>(() =>
    Math.max(minIdx, Math.floor((minIdx + maxIdx) / 2))
  );
  const [jumpWibInput, setJumpWibInput] = useState<string>("");
  const [jumpNote, setJumpNote] = useState<string | null>(null);
  const [humanSide, setHumanSide] = useState<"BUY" | "SELL" | "WAIT">("WAIT");
  const [confidence, setConfidence] = useState<number>(3);
  const [reason, setReason] = useState<string>("");
  const [lockedCase, setLockedCase] = useState<LabCase | null>(null);
  const [revealed, setRevealed] = useState<boolean>(false);

  // Re-center / clamp cursor when dataset changes
  useEffect(() => {
    if (lockedCase) return;
    const mid = Math.max(minIdx, Math.floor((minIdx + maxIdx) / 2));
    setCursorIdx((prev) => {
      if (m5Bars.length === 0) return 0;
      if (prev < minIdx || prev > maxIdx) return mid;
      return prev;
    });
  }, [m5Bars, minIdx, maxIdx, lockedCase]);

  const safeCursor = useMemo(
    () => clampCursorIdx(cursorIdx, minIdx, maxIdx),
    [cursorIdx, minIdx, maxIdx]
  );

  const { asOfBars: asOfM5, futureBars: futureM5 } = useMemo(
    () => sliceLabWindow(m5Bars, safeCursor, REVEAL_BARS),
    [m5Bars, safeCursor]
  );

  const currentBar = asOfM5[asOfM5.length - 1];

  useEffect(() => {
    if (currentBar) {
      setJumpWibInput(toWibDateTimeInput(currentBar.time));
    }
  }, [currentBar?.time]);

  const minWibStr = m5Bars[minIdx] ? formatWib(m5Bars[minIdx].time) : "—";
  const maxWibStr = m5Bars[maxIdx] ? formatWib(m5Bars[maxIdx].time) : "—";

  const handleJumpWib = (e: React.FormEvent) => {
    e.preventDefault();
    if (lockedCase) return;
    const idx = findNearestBarIndexForWib(m5Bars, jumpWibInput, minIdx, maxIdx);
    if (idx === null) {
      setJumpNote("Format tanggal/jam WIB tidak valid.");
      return;
    }
    setCursorIdx(idx);
    setJumpNote(
      `Melompat ke bar #${idx + 1} (${formatWib(m5Bars[idx].time)}).`
    );
  };

  const handleStep = (deltaSec: number) => {
    if (lockedCase) return;
    setJumpNote(null);
    setCursorIdx((prev) =>
      stepCursorBySeconds(m5Bars, prev, deltaSec, minIdx, maxIdx)
    );
  };

  const handleLock = () => {
    if (!currentBar) return;
    // Compute full MTF frames only at Lock time so slider scrubbing stays instant even at 10,000+ bars
    const asOfFrames = buildFramesFromM5(asOfM5);
    const copilotDecision = computeDecision(asOfFrames, {}, false, "scalp");
    const entry = currentBar.close;
    const sl =
      humanSide === "BUY"
        ? entry - 2.5
        : humanSide === "SELL"
          ? entry + 2.5
          : null;
    const tp =
      humanSide === "BUY"
        ? entry + pointsToPrice(150)
        : humanSide === "SELL"
          ? entry - pointsToPrice(150)
          : null;

    setLockedCase({
      id: `lab_${Date.now()}`,
      decisionTime: currentBar.time,
      humanSide,
      humanEntry: humanSide === "WAIT" ? null : entry,
      humanSl: sl,
      humanTp: tp,
      confidence,
      reason,
      copilotDecision,
    });
    setRevealed(false);
  };

  const handleReveal = () => {
    if (!lockedCase || !currentBar) return;
    const humanOutcome = scorePlanOutcome(
      lockedCase.humanSide,
      lockedCase.humanEntry,
      lockedCase.humanSl,
      lockedCase.humanTp,
      futureM5
    );
    const copSide =
      lockedCase.copilotDecision.action === "BUY_PLAN"
        ? "BUY"
        : lockedCase.copilotDecision.action === "SELL_PLAN"
          ? "SELL"
          : "WAIT";
    const copEntry = currentBar.close;
    const copSl =
      lockedCase.copilotDecision.zone.invalid ??
      (copSide === "BUY" ? copEntry - 2.5 : copEntry + 2.5);
    const copTp =
      copSide === "BUY"
        ? copEntry + pointsToPrice(150)
        : copEntry - pointsToPrice(150);
    const copilotOutcome = scorePlanOutcome(
      copSide,
      copEntry,
      copSl,
      copTp,
      futureM5
    );

    const completed: LabCase = {
      ...lockedCase,
      humanOutcome,
      copilotOutcome,
    };
    setLockedCase(completed);
    setRevealed(true);
    onSaveCase(completed);
  };

  const handleReset = () => {
    setLockedCase(null);
    setRevealed(false);
    setReason("");
  };

  // Strict No-Peek: futureM5 is appended ONLY when revealed === true
  const visibleBars = useMemo(
    () =>
      revealed
        ? [...asOfM5.slice(-160), ...futureM5]
        : asOfM5.slice(-180),
    [asOfM5, futureM5, revealed]
  );

  const lines: ChartPriceLine[] = useMemo(() => {
    const out: ChartPriceLine[] = [];
    if (lockedCase?.humanEntry) {
      out.push({
        price: lockedCase.humanEntry,
        color: "#f59e0b",
        title: "Human Entry",
      });
    }
    if (lockedCase?.humanTp) {
      out.push({
        price: lockedCase.humanTp,
        color: "#10b981",
        title: "Human TP +150p",
      });
    }
    if (lockedCase?.humanSl) {
      out.push({
        price: lockedCase.humanSl,
        color: "#ef4444",
        title: "Human SL",
      });
    }
    return out;
  }, [lockedCase]);

  if (m5Bars.length < 40) {
    return (
      <div className="card">
        <h3>Trading Lab — Data M5 Belum Cukup</h3>
        <p className="muted">
          Dataset saat ini memiliki {m5Bars.length} bar M5. Upload data M1 atau
          M5 minimal 40 bar melalui tombol <strong>Data Source</strong> untuk
          menjalankan No-Peek Replay.
        </p>
      </div>
    );
  }

  return (
    <div className="grid-layout">
      <div className="card">
        <div className="card-header">
          <div>
            <span className="muted">
              TRADING LAB — NO-PEEK M5 REPLAY ({m5Bars.length.toLocaleString("id-ID")} BARS)
            </span>
            <h3>
              As-Of Price: {currentBar ? currentBar.close.toFixed(2) : "—"} (
              {currentBar ? formatWib(currentBar.time) : ""})
            </h3>
            <span className="muted">
              Bar #{safeCursor + 1} / {m5Bars.length} · Jendela Replay:{" "}
              {minWibStr} → {maxWibStr}
            </span>
          </div>
        </div>

        <div className="lab-nav-bar">
          <div className="lab-slider-wrap">
            <label>
              Cursor Replay (No-Peek)
              <input
                type="range"
                aria-label="Cursor Replay M5"
                min={minIdx}
                max={maxIdx}
                value={safeCursor}
                disabled={Boolean(lockedCase)}
                onChange={(e) => {
                  setJumpNote(null);
                  setCursorIdx(Number(e.target.value));
                }}
              />
            </label>
          </div>

          <form className="lab-jump-form" onSubmit={handleJumpWib}>
            <label>
              Lompat Tanggal & Jam (WIB)
              <input
                type="datetime-local"
                aria-label="Tanggal dan Jam WIB"
                value={jumpWibInput}
                disabled={Boolean(lockedCase)}
                onChange={(e) => setJumpWibInput(e.target.value)}
              />
            </label>
            <button
              type="submit"
              className="btn btn-sm btn-primary"
              disabled={Boolean(lockedCase)}
            >
              <Calendar size={14} /> Lompat (WIB)
            </button>
          </form>
        </div>

        <div className="btn-row" style={{ marginBottom: 12 }}>
          <button
            type="button"
            className="btn btn-sm"
            disabled={Boolean(lockedCase)}
            onClick={() => handleStep(-86400)}
          >
            -1 Hari
          </button>
          <button
            type="button"
            className="btn btn-sm"
            disabled={Boolean(lockedCase)}
            onClick={() => handleStep(-3600)}
          >
            -1 Jam
          </button>
          <button
            type="button"
            className="btn btn-sm"
            disabled={Boolean(lockedCase)}
            onClick={() => handleStep(-300)}
          >
            -1 Bar
          </button>
          <button
            type="button"
            className="btn btn-sm"
            disabled={Boolean(lockedCase)}
            onClick={() => handleStep(300)}
          >
            +1 Bar
          </button>
          <button
            type="button"
            className="btn btn-sm"
            disabled={Boolean(lockedCase)}
            onClick={() => handleStep(3600)}
          >
            +1 Jam
          </button>
          <button
            type="button"
            className="btn btn-sm"
            disabled={Boolean(lockedCase)}
            onClick={() => handleStep(86400)}
          >
            +1 Hari
          </button>
        </div>

        {jumpNote && <p className="muted" style={{ margin: "0 0 8px" }}>{jumpNote}</p>}

        <CandleChart bars={visibleBars} priceLines={lines} height={360} />
      </div>

      <div className="two-col">
        <div className="card">
          <h3>1. Prediksi Human (Sebelum Reveal)</h3>
          <div className="form-grid">
            <label>
              Keputusan
              <select
                value={humanSide}
                disabled={Boolean(lockedCase)}
                onChange={(e) =>
                  setHumanSide(e.target.value as "BUY" | "SELL" | "WAIT")
                }
              >
                <option value="WAIT">WAIT</option>
                <option value="BUY">BUY (TP +150p)</option>
                <option value="SELL">SELL (TP +150p)</option>
              </select>
            </label>
            <label>
              Confidence (1–5)
              <input
                type="number"
                min={1}
                max={5}
                value={confidence}
                disabled={Boolean(lockedCase)}
                onChange={(e) => setConfidence(Number(e.target.value))}
              />
            </label>
          </div>
          <label className="full-width">
            Alasan / Struktur
            <input
              type="text"
              placeholder="Contoh: H4 bull, M15 pullback..."
              value={reason}
              disabled={Boolean(lockedCase)}
              onChange={(e) => setReason(e.target.value)}
            />
          </label>
          <div className="btn-row">
            {!lockedCase ? (
              <button className="btn btn-primary" onClick={handleLock}>
                <Lock size={14} /> Lock Plan & Run Copilot
              </button>
            ) : !revealed ? (
              <button className="btn btn-primary" onClick={handleReveal}>
                <Eye size={14} /> Reveal {REVEAL_BARS} Bar ke Depan
              </button>
            ) : (
              <button className="btn" onClick={handleReset}>
                <RotateCcw size={14} /> Case Baru
              </button>
            )}
          </div>
        </div>

        <div className="card">
          <h3>2. Hasil Copilot vs Human</h3>
          {!lockedCase ? (
            <p className="muted">
              Lock plan human terlebih dahulu agar Copilot mengevaluasi bar
              yang sama tanpa peek future.
            </p>
          ) : (
            <div className="kv-list">
              <div>
                <span>Copilot Decision</span>
                <strong>
                  {lockedCase.copilotDecision.labelActionId} (
                  {lockedCase.copilotDecision.setupScore}/100)
                </strong>
              </div>
              <div>
                <span>Human Plan</span>
                <strong>
                  {lockedCase.humanSide} (Conf {lockedCase.confidence}/5)
                </strong>
              </div>
              {revealed && lockedCase.humanOutcome && (
                <div>
                  <span>Human Outcome</span>
                  <strong>
                    {lockedCase.humanOutcome.result} (
                    {lockedCase.humanOutcome.points.toFixed(0)}p)
                  </strong>
                </div>
              )}
              {revealed && lockedCase.copilotOutcome && (
                <div>
                  <span>Copilot Outcome</span>
                  <strong>
                    {lockedCase.copilotOutcome.result} (
                    {lockedCase.copilotOutcome.points.toFixed(0)}p)
                  </strong>
                </div>
              )}
            </div>
          )}

          {labCases.length > 0 && (
            <div className="mini-trades">
              <h4>Riwayat Lab ({labCases.length} case)</h4>
              {labCases.slice(0, 4).map((c) => (
                <div key={c.id} className="mini-trade-row">
                  <span>
                    Human: {c.humanSide} ({c.humanOutcome?.result || "-"})
                  </span>
                  <span>
                    Copilot: {c.copilotDecision.action} (
                    {c.copilotOutcome?.result || "-"})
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

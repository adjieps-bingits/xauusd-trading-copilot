import React, { useEffect, useState } from "react";
import { Briefcase, RefreshCw, ShieldCheck, Trash2, Link2 } from "lucide-react";
import type {
  OpenPosition,
  OpenPositionAnalysis,
  PositionRecommendation,
  SimTrade,
} from "../engine/types";

interface OpenPositionCardProps {
  openPosition: OpenPosition | null;
  analysis: OpenPositionAnalysis | null;
  paperOpenTrade: SimTrade | null;
  currentPrice: number | null;
  onSavePosition: (pos: OpenPosition) => void;
  onClosePosition: () => void;
  onSyncFromPaper: () => void;
}

function recClass(rec: PositionRecommendation): string {
  switch (rec) {
    case "TAKE PARTIAL":
      return "rec-badge rec-partial";
    case "AMANKAN SL KE BEP":
      return "rec-badge rec-bep";
    case "WASPADA REVERSAL":
      return "rec-badge rec-warn";
    default:
      return "rec-badge rec-hold";
  }
}

export const OpenPositionCard: React.FC<OpenPositionCardProps> = ({
  openPosition,
  analysis,
  paperOpenTrade,
  currentPrice,
  onSavePosition,
  onClosePosition,
  onSyncFromPaper,
}) => {
  const [side, setSide] = useState<"BUY" | "SELL">(openPosition?.side ?? "BUY");
  const [entryStr, setEntryStr] = useState<string>(
    openPosition ? openPosition.entryPrice.toFixed(2) : ""
  );
  const [slStr, setSlStr] = useState<string>(
    openPosition?.slPrice !== null && openPosition?.slPrice !== undefined
      ? openPosition.slPrice.toFixed(2)
      : ""
  );
  const [tpStr, setTpStr] = useState<string>(
    openPosition?.tpPrice !== null && openPosition?.tpPrice !== undefined
      ? openPosition.tpPrice.toFixed(2)
      : ""
  );
  const [lotsStr, setLotsStr] = useState<string>(
    openPosition ? String(openPosition.lots) : "0.01"
  );
  const [notes, setNotes] = useState<string>(openPosition?.notes ?? "");
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (openPosition) {
      setSide(openPosition.side);
      setEntryStr(openPosition.entryPrice.toFixed(2));
      setSlStr(
        openPosition.slPrice !== null ? openPosition.slPrice.toFixed(2) : ""
      );
      setTpStr(
        openPosition.tpPrice !== null ? openPosition.tpPrice.toFixed(2) : ""
      );
      setLotsStr(String(openPosition.lots));
      setNotes(openPosition.notes ?? "");
      setFormError(null);
    }
  }, [openPosition]);

  const handlePrefillLive = () => {
    if (currentPrice === null) return;
    const entry = Number(currentPrice.toFixed(2));
    const sl = side === "BUY" ? entry - 2.5 : entry + 2.5;
    const tp = side === "BUY" ? entry + 1.5 : entry - 1.5;
    setEntryStr(entry.toFixed(2));
    setSlStr(sl.toFixed(2));
    setTpStr(tp.toFixed(2));
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const entry = Number(entryStr);
    const lots = Number(lotsStr);
    const sl = slStr.trim() === "" ? null : Number(slStr);
    const tp = tpStr.trim() === "" ? null : Number(tpStr);

    if (!Number.isFinite(entry) || entry <= 0) {
      setFormError("Entry price harus berupa angka valid > 0.");
      return;
    }
    if (!Number.isFinite(lots) || lots <= 0) {
      setFormError("Lot harus berupa angka > 0 (misal 0.01).");
      return;
    }
    if (sl !== null && !Number.isFinite(sl)) {
      setFormError("SL tidak valid.");
      return;
    }
    if (tp !== null && !Number.isFinite(tp)) {
      setFormError("TP tidak valid.");
      return;
    }

    setFormError(null);
    onSavePosition({
      id: openPosition?.id ?? `pos_${Date.now()}`,
      side,
      entryPrice: Number(entry.toFixed(2)),
      slPrice: sl !== null ? Number(sl.toFixed(2)) : null,
      tpPrice: tp !== null ? Number(tp.toFixed(2)) : null,
      lots: Number(lots.toFixed(2)),
      source: openPosition?.source ?? "MANUAL",
      openedAtIso: openPosition?.openedAtIso ?? new Date().toISOString(),
      notes: notes.trim() || undefined,
    });
  };

  return (
    <div className="card" data-testid="open-position-card">
      <div className="card-header">
        <div>
          <span className="muted">OPEN POSITION TRACKER (MT5 / BROKER)</span>
          <h3 style={{ margin: "4px 0 0", display: "flex", alignItems: "center", gap: 8 }}>
            <Briefcase size={16} />
            {openPosition
              ? `${openPosition.side} ${openPosition.lots} lot @ ${openPosition.entryPrice.toFixed(2)}`
              : "Pantau Posisi Terbuka"}
          </h3>
        </div>
        {analysis && openPosition && (
          <span className={recClass(analysis.recommendation)} data-testid="open-pos-recommendation">
            {analysis.recommendation}
          </span>
        )}
      </div>

      {openPosition && analysis && (
        <div className="open-pos-metrics">
          <div className="metrics-row">
            <div className="metric">
              <span className="metric-label">Floating Poin</span>
              <span
                className={`metric-val ${analysis.floatingPoints >= 0 ? "text-green" : "text-red"}`}
                data-testid="open-pos-floating-pts"
              >
                {analysis.floatingPoints >= 0 ? "+" : ""}
                {analysis.floatingPoints} pts
              </span>
            </div>
            <div className="metric">
              <span className="metric-label">Floating USD</span>
              <span
                className={`metric-val ${analysis.floatingUsd >= 0 ? "text-green" : "text-red"}`}
              >
                {analysis.floatingUsd >= 0 ? "+" : "-"}$
                {Math.abs(analysis.floatingUsd).toFixed(2)}
              </span>
            </div>
            <div className="metric">
              <span className="metric-label">Jarak ke SL</span>
              <span className="metric-val">
                {analysis.distanceToSlPoints !== null
                  ? `${analysis.distanceToSlPoints} pts`
                  : "—"}
              </span>
            </div>
            <div className="metric">
              <span className="metric-label">Jarak ke TP</span>
              <span className="metric-val">
                {analysis.distanceToTpPoints !== null
                  ? `${analysis.distanceToTpPoints} pts`
                  : "—"}
              </span>
            </div>
          </div>

          <div className="alert alert-ok" style={{ marginTop: 0 }}>
            <ShieldCheck size={16} />
            <div>
              {analysis.reasons.map((r, idx) => (
                <div key={idx}>{r}</div>
              ))}
            </div>
          </div>
        </div>
      )}

      <form onSubmit={handleSubmit} className="open-pos-form">
        <div className="pos-form-grid">
          <label>
            Side
            <select
              value={side}
              onChange={(e) => setSide(e.target.value as "BUY" | "SELL")}
              data-testid="open-pos-side"
            >
              <option value="BUY">BUY</option>
              <option value="SELL">SELL</option>
            </select>
          </label>
          <label>
            Entry Price
            <input
              type="number"
              step="0.01"
              placeholder="misal 3025.50"
              value={entryStr}
              onChange={(e) => setEntryStr(e.target.value)}
              data-testid="open-pos-entry"
            />
          </label>
          <label>
            Stop Loss (SL)
            <input
              type="number"
              step="0.01"
              placeholder="opsional"
              value={slStr}
              onChange={(e) => setSlStr(e.target.value)}
              data-testid="open-pos-sl"
            />
          </label>
          <label>
            Take Profit (TP)
            <input
              type="number"
              step="0.01"
              placeholder="opsional"
              value={tpStr}
              onChange={(e) => setTpStr(e.target.value)}
              data-testid="open-pos-tp"
            />
          </label>
          <label>
            Lot
            <input
              type="number"
              step="0.01"
              min="0.01"
              value={lotsStr}
              onChange={(e) => setLotsStr(e.target.value)}
              data-testid="open-pos-lots"
            />
          </label>
          <label>
            Catatan Posisi
            <input
              type="text"
              placeholder="misal Entry di Fib 50%"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          </label>
        </div>

        {formError && <div className="alert alert-danger">{formError}</div>}

        <div className="btn-row">
          <button
            type="submit"
            className="btn btn-primary btn-sm"
            data-testid="open-pos-save-btn"
          >
            <RefreshCw size={13} />{" "}
            {openPosition ? "Update Posisi" : "Track Open Position"}
          </button>

          {currentPrice !== null && (
            <button
              type="button"
              className="btn btn-sm"
              onClick={handlePrefillLive}
            >
              Isi Harga Live (${currentPrice.toFixed(2)})
            </button>
          )}

          {paperOpenTrade && (
            <button
              type="button"
              className="btn btn-sm"
              onClick={onSyncFromPaper}
              data-testid="sync-paper-pos-btn"
            >
              <Link2 size={13} /> Sync dari Paper ({paperOpenTrade.side})
            </button>
          )}

          {openPosition && (
            <button
              type="button"
              className="btn btn-danger btn-sm"
              onClick={onClosePosition}
              data-testid="open-pos-close-btn"
            >
              <Trash2 size={13} /> Close / Hapus
            </button>
          )}
        </div>
      </form>
    </div>
  );
};

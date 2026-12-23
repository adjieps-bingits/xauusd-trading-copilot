import React from "react";
import type { MarketMapResult } from "../engine/types";

interface MarketMapTabProps {
  marketMap: MarketMapResult;
}

export const MarketMapTab: React.FC<MarketMapTabProps> = ({ marketMap }) => {
  const { character, fibonacci, snr, plans } = marketMap;

  return (
    <div className="grid-layout">
      <div className="card">
        <div className="card-header">
          <div>
            <span className="muted">MARKET ANALYST — DAILY / LIVE MAP</span>
            <h2>
              {character.label}{" "}
              <span className="muted-code">({character.character})</span>
            </h2>
          </div>
          <div className="score-box">
            <span className="score-num">{character.aggression}</span>
            <span className="score-den">/5 Aggr</span>
          </div>
        </div>

        <div className="metrics-row">
          <div className="metric">
            <span className="metric-label">Preferred</span>
            <span className="metric-val">{character.preferred}</span>
          </div>
          <div className="metric">
            <span className="metric-label">ATR Regime</span>
            <span className="metric-val">
              {character.atr.regime} ({character.atr.pct}%)
            </span>
          </div>
          <div className="metric">
            <span className="metric-label">Mode Hint</span>
            <span className="metric-val">{character.modeHint}</span>
          </div>
        </div>

        <div className="two-col">
          <div>
            <h4>Alasan Character:</h4>
            <ul className="clean-list">
              {character.reasons.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          </div>
          <div>
            <h4>Rencana Map (Human + Review):</h4>
            <ul className="clean-list">
              {plans.map((p, i) => (
                <li key={i}>{p}</li>
              ))}
            </ul>
          </div>
        </div>
      </div>

      <div className="two-col">
        <div className="card">
          <h3>Fibonacci Area</h3>
          {fibonacci.ok ? (
            <>
              <p className="muted">{fibonacci.note}</p>
              <div className="kv-list">
                <div>
                  <span>Direction / Bias</span>
                  <strong>
                    {fibonacci.direction} ({fibonacci.sideBias})
                  </strong>
                </div>
                <div>
                  <span>Sweet Spot (38.2–61.8)</span>
                  <strong>
                    {fibonacci.areaLo} – {fibonacci.areaHi}
                  </strong>
                </div>
                <div>
                  <span>Near Area?</span>
                  <strong>{fibonacci.nearArea ? "YA" : "BELUM"}</strong>
                </div>
              </div>
              <div className="fib-grid">
                {Object.entries(fibonacci.levels || {}).map(([lvl, px]) => (
                  <div key={lvl} className="fib-chip">
                    <span>{lvl}%</span>
                    <strong>{px.toFixed(2)}</strong>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <p className="muted">{fibonacci.reason}</p>
          )}
        </div>

        <div className="card">
          <h3>SNR Map (Tolerance ±{snr.tol})</h3>
          <p className="muted">{snr.note}</p>
          <div className="two-col">
            <div>
              <h4>Resistances</h4>
              {snr.resistances.map((r, i) => (
                <div key={i} className="snr-row">
                  <span className="text-red">{r.price.toFixed(2)}</span>
                  <span className="muted">
                    str {r.strength}/10 ({r.touches}x)
                  </span>
                </div>
              ))}
            </div>
            <div>
              <h4>Supports</h4>
              {snr.supports.map((s, i) => (
                <div key={i} className="snr-row">
                  <span className="text-green">{s.price.toFixed(2)}</span>
                  <span className="muted">
                    str {s.strength}/10 ({s.touches}x)
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

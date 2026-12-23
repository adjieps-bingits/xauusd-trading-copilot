import React, { useEffect, useMemo, useState } from "react";
import {
  Activity,
  Compass,
  FlaskConical,
  BookOpen,
  Sparkles,
  Settings,
  Upload,
  RefreshCw,
} from "lucide-react";
import { ActionCardTab } from "./components/ActionCardTab";
import { MarketMapTab } from "./components/MarketMapTab";
import { TradingLabTab } from "./components/TradingLabTab";
import { MemoryJournalTab } from "./components/MemoryJournalTab";
import { BroGsTab } from "./components/BroGsTab";
import { buildMarketMap } from "./engine/analyst";
import {
  buildFramesFromM5,
  fetchTwelveDataFrames,
  generateSampleFrames,
  parseOhlcvCsv,
} from "./engine/dataFeed";
import { computeDecision } from "./engine/decisionV3";
import {
  evaluateExit,
  priceToPoints,
  resolveExitPersonality,
} from "./engine/exitEngine";
import {
  isStrongTrendHelper,
} from "./engine/lifecycleHelper";
import {
  recordTradeClose,
  recordTradeOpen,
} from "./engine/lifecycle";
import type {
  Frames,
  JournalEntry,
  LabCase,
  LifecycleState,
  SimTrade,
  TraderProfile,
} from "./engine/types";
import { storage, type AppSettings } from "./services/storage";

type TabId = "action" | "map" | "lab" | "memory" | "brogs";

export const App: React.FC = () => {
  const [tab, setTab] = useState<TabId>("action");
  const [frames, setFrames] = useState<Frames>(() => generateSampleFrames());
  const [sourceLabel, setSourceLabel] = useState<string>("Sample XAUUSD");
  const [settings, setSettings] = useState<AppSettings>(() =>
    storage.getSettings()
  );
  const [profile, setProfile] = useState<TraderProfile>(() =>
    storage.getProfile()
  );
  const [lifecycle, setLifecycle] = useState<LifecycleState>(() =>
    storage.getLifecycle()
  );
  const [trades, setTrades] = useState<SimTrade[]>(() => storage.getTrades());
  const [journal, setJournal] = useState<JournalEntry[]>(() =>
    storage.getJournal()
  );
  const [labCases, setLabCases] = useState<LabCase[]>(() =>
    storage.getLabCases()
  );
  const [showSettings, setShowSettings] = useState(false);
  const [feedError, setFeedError] = useState<string | null>(null);
  const [loadingFeed, setLoadingFeed] = useState(false);

  const openTrade = useMemo(
    () => trades.find((t) => t.status === "OPEN") || null,
    [trades]
  );

  const marketMap = useMemo(() => buildMarketMap(frames, "XAUUSD"), [frames]);

  const decision = useMemo(() => {
    const warnings: string[] = [];
    if (settings.bigWinFlag || settings.sessionPnlPct >= 50) {
      warnings.push("Trader Memory: big win / high PnL — mode PROTECT → WAIT.");
    }
    return computeDecision(
      frames,
      {
        profile,
        warnings,
        sessionPnlPct: settings.sessionPnlPct,
        bigWinFlag: settings.bigWinFlag,
        forceProtectWait: settings.bigWinFlag || settings.sessionPnlPct >= 50,
      },
      Boolean(openTrade),
      "scalp"
    );
  }, [frames, profile, settings, openTrade]);

  const personality = useMemo(
    () =>
      resolveExitPersonality(
        settings.balance,
        marketMap.character.character,
        marketMap.character.aggression
      ),
    [settings.balance, marketMap]
  );

  // Auto-check Exit Engine v2 & SL when price updates
  useEffect(() => {
    if (!openTrade || decision.price === null) return;
    const px = decision.price;
    const hitSl =
      openTrade.side === "BUY"
        ? px <= openTrade.slPrice
        : px >= openTrade.slPrice;
    if (hitSl) {
      handleCloseTrade("SL", openTrade.slPrice);
      return;
    }
    const exitEval = evaluateExit(
      openTrade.side,
      openTrade.entryPrice,
      px,
      personality,
      Boolean(openTrade.partialDone)
    );
    if (exitEval) {
      handleCloseTrade(exitEval.reason, exitEval.exitPrice);
    }
  }, [decision.price]);

  const updateSettings = (next: AppSettings) => {
    setSettings(next);
    storage.saveSettings(next);
  };

  const handleOpenTrade = (
    side: "BUY" | "SELL",
    entry: number,
    sl: number,
    oppId: string
  ) => {
    const newTrade: SimTrade = {
      id: `sim_${Date.now()}`,
      side,
      entryPrice: entry,
      slPrice: sl,
      tpPoints: personality.scalpPoints,
      lots: 0.01,
      openedAt: new Date().toISOString(),
      opportunityId: oppId,
      status: "OPEN",
    };
    const nextTrades = [newTrade, ...trades];
    const nextLife = recordTradeOpen(lifecycle);
    setTrades(nextTrades);
    setLifecycle(nextLife);
    storage.saveTrades(nextTrades);
    storage.saveLifecycle(nextLife);
  };

  const handleCloseTrade = (reason: string, customExitPrice?: number) => {
    if (!openTrade) return;
    const exitPx = customExitPrice ?? decision.price ?? openTrade.entryPrice;
    const dir = openTrade.side === "BUY" ? 1 : -1;
    const netPts = priceToPoints((exitPx - openTrade.entryPrice) * dir);
    const pnlUsd = netPts * 0.01; // ~$1 per 100 pts on 0.01 lot

    const nextTrades = trades.map((t) =>
      t.id === openTrade.id
        ? {
            ...t,
            status: "CLOSED" as const,
            closedAt: new Date().toISOString(),
            exitPrice: exitPx,
            exitReason: reason,
            netPoints: netPts,
            pnlUsd,
          }
        : t
    );
    const nextLife = recordTradeClose(lifecycle, {
      reason,
      pnlUsd,
      oppId: openTrade.opportunityId,
      zoneLo: decision.zone.lo,
      zoneHi: decision.zone.hi,
      strongTrend: isStrongTrendHelper(marketMap),
    });

    setTrades(nextTrades);
    setLifecycle(nextLife);
    storage.saveTrades(nextTrades);
    storage.saveLifecycle(nextLife);
  };

  const handleCsvUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setFeedError(null);
    try {
      const text = await file.text();
      const bars = parseOhlcvCsv(text);
      setFrames(buildFramesFromM5(bars));
      setSourceLabel(`CSV: ${file.name} (${bars.length} bars)`);
    } catch (err) {
      setFeedError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleRefreshTwelveData = async () => {
    if (!settings.twelveDataKey) {
      setFeedError("Isi TwelveData API Key dulu di Settings.");
      return;
    }
    setLoadingFeed(true);
    setFeedError(null);
    try {
      const live = await fetchTwelveDataFrames(
        settings.twelveDataKey,
        settings.twelveDataSymbol || "XAU/USD"
      );
      setFrames(live);
      setSourceLabel(
        `TwelveData Live (${new Date().toLocaleTimeString("id-ID")})`
      );
    } catch (err) {
      setFeedError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoadingFeed(false);
    }
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <h1>XAUUSD Trading Copilot</h1>
          <span>
            Time–Price Intelligence · {sourceLabel} ·{" "}
            {decision.price !== null ? `$${decision.price.toFixed(2)}` : "-"}
          </span>
        </div>

        <div className="topbar-actions">
          <label className="btn btn-sm">
            <Upload size={14} /> Upload M5 CSV
            <input type="file" accept=".csv,.txt" hidden onChange={handleCsvUpload} />
          </label>
          <button
            className="btn btn-sm"
            onClick={handleRefreshTwelveData}
            disabled={loadingFeed}
          >
            <RefreshCw size={14} />{" "}
            {loadingFeed ? "Loading..." : "Sync TwelveData"}
          </button>
          <button
            className="btn btn-sm"
            onClick={() => setShowSettings((v) => !v)}
          >
            <Settings size={14} /> Settings
          </button>
        </div>
      </header>

      {feedError && <div className="alert alert-danger">{feedError}</div>}

      {showSettings && (
        <div className="settings-drawer">
          <h3>API & Feed Settings (Disimpan di Browser LocalStorage)</h3>
          <div className="form-grid">
            <label>
              TwelveData API Key (Opsional Live Feed)
              <input
                type="password"
                placeholder="Isi key twelvedata.com..."
                value={settings.twelveDataKey}
                onChange={(e) =>
                  updateSettings({ ...settings, twelveDataKey: e.target.value })
                }
              />
            </label>
            <label>
              Gemini API Key Fallback (Opsional jika belum set di Cloud Run)
              <input
                type="password"
                placeholder="AIza..."
                value={settings.geminiKey}
                onChange={(e) =>
                  updateSettings({ ...settings, geminiKey: e.target.value })
                }
              />
            </label>
          </div>
          <p className="muted">
            Jika di-deploy ke Google Cloud Run lewat AI Studio, cukup set{" "}
            <code>GEMINI_API_KEY</code> di Environment Variable Cloud Run agar
            aman di server.
          </p>
        </div>
      )}

      <nav className="tabs">
        <button
          className={tab === "action" ? "tab-btn active" : "tab-btn"}
          onClick={() => setTab("action")}
        >
          <Activity size={16} /> Kartu Aksi Live
        </button>
        <button
          className={tab === "map" ? "tab-btn active" : "tab-btn"}
          onClick={() => setTab("map")}
        >
          <Compass size={16} /> Daily Market Map
        </button>
        <button
          className={tab === "lab" ? "tab-btn active" : "tab-btn"}
          onClick={() => setTab("lab")}
        >
          <FlaskConical size={16} /> Trading Lab
        </button>
        <button
          className={tab === "memory" ? "tab-btn active" : "tab-btn"}
          onClick={() => setTab("memory")}
        >
          <BookOpen size={16} /> Memory & Journal
        </button>
        <button
          className={tab === "brogs" ? "tab-btn active" : "tab-btn"}
          onClick={() => setTab("brogs")}
        >
          <Sparkles size={16} /> Bro GS (Gemini AI)
        </button>
      </nav>

      <main>
        {tab === "action" && (
          <ActionCardTab
            frames={frames}
            decision={decision}
            personality={personality}
            lifecycle={lifecycle}
            openTrade={openTrade}
            recentTrades={trades.filter((t) => t.status === "CLOSED")}
            onOpenPaperTrade={handleOpenTrade}
            onClosePaperTrade={(r) => handleCloseTrade(r)}
          />
        )}
        {tab === "map" && <MarketMapTab marketMap={marketMap} />}
        {tab === "lab" && (
          <TradingLabTab
            m5Bars={frames.M5 || []}
            labCases={labCases}
            onSaveCase={(c) => {
              const next = [c, ...labCases];
              setLabCases(next);
              storage.saveLabCases(next);
            }}
          />
        )}
        {tab === "memory" && (
          <MemoryJournalTab
            profile={profile}
            settings={settings}
            journal={journal}
            copilotAction={decision.action}
            currentPrice={decision.price}
            onSaveProfile={(p) => {
              setProfile(p);
              storage.saveProfile(p);
            }}
            onUpdateSettings={updateSettings}
            onAddJournal={(entry) => {
              const now = new Date();
              const full: JournalEntry = {
                ...entry,
                id: `j_${Date.now()}`,
                tsIso: now.toISOString(),
                tsWib:
                  now.toLocaleString("sv-SE", { timeZone: "Asia/Jakarta" }) +
                  " WIB",
              };
              const next = [full, ...journal];
              setJournal(next);
              storage.saveJournal(next);
            }}
            onExportJson={() => {
              const blob = new Blob([storage.exportAllJson()], {
                type: "application/json",
              });
              const a = document.createElement("a");
              a.href = URL.createObjectURL(blob);
              a.download = `xaucopilot-backup-${new Date().toISOString().slice(0, 10)}.json`;
              a.click();
            }}
            onImportJson={(raw) => {
              storage.importAllJson(raw);
              setSettings(storage.getSettings());
              setProfile(storage.getProfile());
              setLifecycle(storage.getLifecycle());
              setTrades(storage.getTrades());
              setJournal(storage.getJournal());
              setLabCases(storage.getLabCases());
            }}
          />
        )}
        {tab === "brogs" && (
          <BroGsTab
            decision={decision}
            marketMap={marketMap}
            lifecycle={lifecycle}
            profile={profile}
            journal={journal}
            apiKey={settings.geminiKey}
          />
        )}
      </main>
    </div>
  );
};

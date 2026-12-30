import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  Compass,
  FlaskConical,
  BookOpen,
  Sparkles,
  Settings,
  Database,
  RefreshCw,
  Radio,
} from "lucide-react";
import { ActionCardTab } from "./components/ActionCardTab";
import { MarketMapTab } from "./components/MarketMapTab";
import { TradingLabTab } from "./components/TradingLabTab";
import { MemoryJournalTab } from "./components/MemoryJournalTab";
import { BroGsTab } from "./components/BroGsTab";
import { DataManagerModal } from "./components/DataManagerModal";
import { buildMarketMap } from "./engine/analyst";
import {
  fetchLiveXauusdFromProxy,
  formatWib,
  generateSampleFrames,
  type CsvParseReport,
} from "./engine/dataFeed";
import { computeDecision } from "./engine/decisionV3";
import {
  evaluateExit,
  pointsToPrice,
  priceToPoints,
  resolveExitPersonality,
} from "./engine/exitEngine";
import { isStrongTrendHelper } from "./engine/lifecycleHelper";
import { recordTradeClose, recordTradeOpen } from "./engine/lifecycle";
import {
  analyzeOpenPosition,
  buildLiveReportMarkdown,
  evaluateAllStrategies,
} from "./engine/strategies";
import type {
  ChatMessage,
  CustomStrategyConfig,
  Frames,
  JournalEntry,
  LabCase,
  LifecycleState,
  LiveSourceMode,
  OpenPosition,
  SimTrade,
  StrategyId,
  TraderProfile,
} from "./engine/types";
import {
  clearStoredDataset,
  loadStoredDataset,
  saveStoredDataset,
  type StoredDataset,
} from "./services/barStore";
import { chatWithBroGs } from "./services/geminiService";
import { storage, type AppSettings } from "./services/storage";

type TabId = "action" | "map" | "lab" | "memory" | "brogs";

function nowWibStr(): string {
  return formatWib(Math.floor(Date.now() / 1000));
}

export const App: React.FC = () => {
  const [tab, setTab] = useState<TabId>("action");
  const [frames, setFrames] = useState<Frames>(() => generateSampleFrames());
  const [sourceMode, setSourceMode] = useState<LiveSourceMode>("SAMPLE");
  const [sourceLabel, setSourceLabel] = useState<string>("Sample XAUUSD");
  const [lastUpdatedWib, setLastUpdatedWib] = useState<string>(() => nowWibStr());
  const [liveWarnings, setLiveWarnings] = useState<string[]>([]);

  const [storedDataset, setStoredDataset] = useState<StoredDataset | null>(
    null
  );
  const [showDataManager, setShowDataManager] = useState(false);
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
  const [customConfig, setCustomConfig] = useState<CustomStrategyConfig>(() =>
    storage.getCustomStrategy()
  );
  const [openPosition, setOpenPosition] = useState<OpenPosition | null>(() =>
    storage.getOpenPosition()
  );

  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);

  const [showSettings, setShowSettings] = useState(false);
  const [feedError, setFeedError] = useState<string | null>(null);
  const [loadingFeed, setLoadingFeed] = useState(false);

  const settingsRef = useRef(settings);
  settingsRef.current = settings;

  const updateSettings = useCallback((next: AppSettings) => {
    setSettings(next);
    storage.saveSettings(next);
  }, []);

  const handleFetchLiveProxy = useCallback(
    async (silent = false) => {
      const curSettings = settingsRef.current;
      if (!silent) {
        setLoadingFeed(true);
        setFeedError(null);
      }
      try {
        const live = await fetchLiveXauusdFromProxy(
          curSettings.twelveDataKey,
          curSettings.twelveDataSymbol || "XAU/USD"
        );
        setFrames(live.frames);
        setSourceMode("LIVE");
        setSourceLabel(`${live.provider} (${live.symbol})`);
        setLastUpdatedWib(live.fetchedAtWib || nowWibStr());
        setLiveWarnings(live.warnings || []);
        setFeedError(null);
        if (curSettings.dataSource !== "live") {
          const updated = { ...curSettings, dataSource: "live" as const };
          setSettings(updated);
          storage.saveSettings(updated);
        }
      } catch (err) {
        if (!silent) {
          setFeedError(err instanceof Error ? err.message : String(err));
        }
      } finally {
        if (!silent) {
          setLoadingFeed(false);
        }
      }
    },
    []
  );

  // Restore persisted IndexedDB dataset or bootstrap Live XAUUSD Feed on startup
  useEffect(() => {
    let cancelled = false;
    const currentSettings = storage.getSettings();

    loadStoredDataset()
      .then((saved) => {
        if (cancelled) return;
        if (saved) {
          setStoredDataset(saved);
        }
        if (currentSettings.dataSource === "csv" && saved) {
          setFrames(saved.frames);
          setSourceMode("CSV");
          setSourceLabel(saved.sourceLabel);
          setLastUpdatedWib(formatWib(Math.floor(Date.parse(saved.savedAtIso) / 1000)));
          return;
        }
        // Automatically fetch live daily & intraday feed on startup unless user explicitly picked CSV
        handleFetchLiveProxy(true);
      })
      .catch(() => {
        if (!cancelled && currentSettings.dataSource !== "csv") {
          handleFetchLiveProxy(true);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [handleFetchLiveProxy]);

  // Auto-Live Polling every 60 seconds when enabled
  useEffect(() => {
    if (!settings.autoPollEnabled) return;
    const id = window.setInterval(() => {
      handleFetchLiveProxy(true);
    }, 60_000);
    return () => window.clearInterval(id);
  }, [settings.autoPollEnabled, handleFetchLiveProxy]);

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

  const strategyBundle = useMemo(
    () =>
      evaluateAllStrategies({
        frames,
        decisionV3: decision,
        marketMap,
        personality,
        customConfig,
      }),
    [frames, decision, marketMap, personality, customConfig]
  );

  const openPositionAnalysis = useMemo(
    () =>
      openPosition
        ? analyzeOpenPosition(
            openPosition,
            decision.price,
            decision,
            marketMap,
            strategyBundle.harmonicScan.best
          )
        : null,
    [openPosition, decision, marketMap, strategyBundle.harmonicScan.best]
  );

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

  const handleCloseTrade = useCallback(
    (reason: string, customExitPrice?: number) => {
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
    },
    [openTrade, decision, trades, lifecycle, marketMap]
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
  }, [decision.price, openTrade, personality, handleCloseTrade]);

  const handleApplyParsedDataset = async (
    report: CsvParseReport,
    fileName: string
  ) => {
    setFeedError(null);
    setLiveWarnings([]);
    const label = `CSV (${report.detectedTf}): ${fileName} (${report.validCount.toLocaleString("id-ID")} bars)`;
    const record: StoredDataset = {
      id: "active_dataset",
      sourceLabel: label,
      fileName,
      detectedTf: report.detectedTf,
      barCount: report.validCount,
      m15Count: report.frames.M15?.length ?? 0,
      h1Count: report.frames.H1?.length ?? 0,
      h4Count: report.h4Count,
      startWib: report.startWib,
      endWib: report.endWib,
      savedAtIso: new Date().toISOString(),
      frames: report.frames,
    };
    await saveStoredDataset(record);
    setStoredDataset(record);
    setFrames(report.frames);
    setSourceMode("CSV");
    setSourceLabel(label);
    setLastUpdatedWib(nowWibStr());
    updateSettings({ ...settings, dataSource: "csv", autoPollEnabled: false });
  };

  const handleLoadStoredDataset = () => {
    if (!storedDataset) return;
    setFeedError(null);
    setLiveWarnings([]);
    setFrames(storedDataset.frames);
    setSourceMode("CSV");
    setSourceLabel(storedDataset.sourceLabel);
    setLastUpdatedWib(
      formatWib(Math.floor(Date.parse(storedDataset.savedAtIso) / 1000))
    );
    updateSettings({ ...settings, dataSource: "csv", autoPollEnabled: false });
  };

  const handleResetToSample = () => {
    setFeedError(null);
    setLiveWarnings([]);
    setFrames(generateSampleFrames());
    setSourceMode("SAMPLE");
    setSourceLabel("Sample XAUUSD");
    setLastUpdatedWib(nowWibStr());
    updateSettings({
      ...settings,
      dataSource: "sample",
      autoPollEnabled: false,
    });
  };

  const handleClearStoredDataset = async () => {
    await clearStoredDataset();
    setStoredDataset(null);
    if (settings.dataSource === "csv") {
      setFrames(generateSampleFrames());
      setSourceMode("SAMPLE");
      setSourceLabel("Sample XAUUSD");
      setLastUpdatedWib(nowWibStr());
      updateSettings({
        ...settings,
        dataSource: "sample",
        autoPollEnabled: false,
      });
    }
  };

  const handleToggleAutoPoll = () => {
    const nextEnabled = !settings.autoPollEnabled;
    updateSettings({
      ...settings,
      autoPollEnabled: nextEnabled,
      dataSource: nextEnabled ? "live" : settings.dataSource,
    });
    if (nextEnabled) {
      handleFetchLiveProxy(false);
    }
  };

  const handleSelectStrategy = (id: StrategyId) => {
    updateSettings({ ...settings, selectedStrategy: id });
  };

  const handleUpdateCustomConfig = (next: CustomStrategyConfig) => {
    setCustomConfig(next);
    storage.saveCustomStrategy(next);
  };

  const handleSaveOpenPosition = (pos: OpenPosition) => {
    setOpenPosition(pos);
    storage.saveOpenPosition(pos);
  };

  const handleCloseOpenPosition = () => {
    setOpenPosition(null);
    storage.saveOpenPosition(null);
  };

  const handleSyncPaperToOpenPosition = () => {
    if (!openTrade) return;
    const tp =
      openTrade.side === "BUY"
        ? Number((openTrade.entryPrice + pointsToPrice(openTrade.tpPoints)).toFixed(2))
        : Number((openTrade.entryPrice - pointsToPrice(openTrade.tpPoints)).toFixed(2));
    const synced: OpenPosition = {
      id: `pos_sim_${openTrade.id}`,
      side: openTrade.side,
      entryPrice: openTrade.entryPrice,
      slPrice: openTrade.slPrice,
      tpPrice: tp,
      lots: openTrade.lots,
      source: "PAPER_SIM",
      openedAtIso: openTrade.openedAt,
      notes: `Synced dari Paper Simulator (${openTrade.opportunityId})`,
    };
    handleSaveOpenPosition(synced);
  };

  const handleSendChat = async (text: string) => {
    const userMsg: ChatMessage = {
      id: `msg_u_${Date.now()}`,
      role: "user",
      text,
      tsWib: nowWibStr(),
    };
    const nextHistory = [...chatMessages, userMsg];
    setChatMessages(nextHistory);
    setChatLoading(true);
    setChatError(null);

    try {
      const reply = await chatWithBroGs({
        messages: nextHistory,
        liveContext: {
          sourceMode,
          sourceLabel,
          lastUpdatedWib,
          frames,
          activeStrategyId: settings.selectedStrategy,
          evaluations: strategyBundle.evaluations,
          harmonicBest: strategyBundle.harmonicScan.best,
          decision,
          marketMap,
          openPosition,
          openPositionAnalysis,
          lifecycle,
          profile,
          recentJournal: journal,
        },
      });

      const assistantMsg: ChatMessage = {
        id: `msg_a_${Date.now()}`,
        role: "assistant",
        text: reply,
        tsWib: nowWibStr(),
      };
      setChatMessages([...nextHistory, assistantMsg]);
    } catch (err) {
      setChatError(err instanceof Error ? err.message : String(err));
    } finally {
      setChatLoading(false);
    }
  };

  const handleCopyLiveReport = async (): Promise<boolean> => {
    const markdown = buildLiveReportMarkdown({
      sourceMode,
      sourceLabel,
      lastUpdatedWib,
      price: decision.price,
      activeStrategyId: settings.selectedStrategy,
      evaluations: strategyBundle.evaluations,
      harmonicBest: strategyBundle.harmonicScan.best,
      marketMap,
      lifecycle,
      openPosition,
      openPositionAnalysis,
      chatMessages,
    });

    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(markdown);
        return true;
      }
    } catch {
      // Fallback below
    }

    try {
      const ta = document.createElement("textarea");
      ta.value = markdown;
      ta.style.position = "fixed";
      ta.style.left = "-9999px";
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
      return true;
    } catch {
      return false;
    }
  };

  const sourceBadgeClass =
    sourceMode === "LIVE"
      ? "source-badge source-badge-live"
      : sourceMode === "CSV"
        ? "source-badge source-badge-csv"
        : "source-badge source-badge-sample";

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-title-row">
            <h1>XAUUSD Trading Copilot</h1>
            <span className={sourceBadgeClass} data-testid="source-mode-badge">
              {sourceMode}
            </span>
          </div>
          <span>
            Time–Price Intelligence · {sourceLabel} ·{" "}
            {decision.price !== null ? `$${decision.price.toFixed(2)}` : "-"} ·
            Update: {lastUpdatedWib}
          </span>
        </div>

        <div className="topbar-actions">
          <button
            type="button"
            className="btn btn-sm btn-primary"
            onClick={() => handleFetchLiveProxy(false)}
            disabled={loadingFeed}
            data-testid="sync-live-btn"
          >
            <RefreshCw size={14} />{" "}
            {loadingFeed ? "Syncing..." : "Sync Live"}
          </button>
          <button
            type="button"
            className={
              settings.autoPollEnabled
                ? "btn btn-sm btn-auto-live-on"
                : "btn btn-sm"
            }
            onClick={handleToggleAutoPoll}
            data-testid="auto-poll-btn"
          >
            <Radio size={14} /> Auto-Live (60s):{" "}
            {settings.autoPollEnabled ? "ON" : "OFF"}
          </button>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setShowDataManager(true)}
            data-testid="data-source-btn"
          >
            <Database size={14} /> Data Source
          </button>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setShowSettings((v) => !v)}
          >
            <Settings size={14} /> Settings
          </button>
        </div>
      </header>

      <DataManagerModal
        open={showDataManager}
        onClose={() => setShowDataManager(false)}
        activeSourceLabel={sourceLabel}
        activeFrames={frames}
        storedDataset={storedDataset}
        onApplyParsedDataset={handleApplyParsedDataset}
        onLoadStoredDataset={handleLoadStoredDataset}
        onResetToSample={handleResetToSample}
        onClearStoredDataset={handleClearStoredDataset}
      />

      {feedError && <div className="alert alert-danger">{feedError}</div>}
      {liveWarnings.length > 0 && !feedError && (
        <div className="alert alert-warn" style={{ fontSize: "0.8rem" }}>
          {liveWarnings[0]}
        </div>
      )}

      {showSettings && (
        <div className="settings-drawer">
          <h3>API & Feed Settings (Disimpan di Browser LocalStorage)</h3>
          <div className="form-grid">
            <label>
              TwelveData API Key (Prioritas 1 Live Feed)
              <input
                type="password"
                placeholder="Isi key twelvedata.com (opsional, fallback Yahoo/GC=F aktif)..."
                value={settings.twelveDataKey}
                onChange={(e) =>
                  updateSettings({ ...settings, twelveDataKey: e.target.value })
                }
              />
            </label>
            <label>
              Simbol TwelveData
              <input
                type="text"
                value={settings.twelveDataSymbol}
                onChange={(e) =>
                  updateSettings({
                    ...settings,
                    twelveDataSymbol: e.target.value,
                  })
                }
              />
            </label>
            <label>
              Saldo Akun ($ — Exit Personality)
              <input
                type="number"
                min={50}
                step={50}
                value={settings.balance}
                onChange={(e) =>
                  updateSettings({
                    ...settings,
                    balance: Number(e.target.value) || 300,
                  })
                }
              />
            </label>
          </div>
          <p className="muted">
            Konfigurasi Gemini dikelola otomatis di server. Opsional: isi{" "}
            <code>TWELVEDATA_API_KEY</code> di atas atau di Environment Variable server.
          </p>
        </div>
      )}

      <nav className="tabs">
        <button
          type="button"
          className={tab === "action" ? "tab-btn active" : "tab-btn"}
          onClick={() => setTab("action")}
        >
          <Activity size={16} /> Kartu Aksi Live
        </button>
        <button
          type="button"
          className={tab === "map" ? "tab-btn active" : "tab-btn"}
          onClick={() => setTab("map")}
        >
          <Compass size={16} /> Daily Market Map
        </button>
        <button
          type="button"
          className={tab === "lab" ? "tab-btn active" : "tab-btn"}
          onClick={() => setTab("lab")}
        >
          <FlaskConical size={16} /> Trading Lab
        </button>
        <button
          type="button"
          className={tab === "memory" ? "tab-btn active" : "tab-btn"}
          onClick={() => setTab("memory")}
        >
          <BookOpen size={16} /> Memory & Journal
        </button>
        <button
          type="button"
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
            sourceMode={sourceMode}
            sourceLabel={sourceLabel}
            lastUpdatedWib={lastUpdatedWib}
            selectedStrategy={settings.selectedStrategy}
            onSelectStrategy={handleSelectStrategy}
            evaluations={strategyBundle.evaluations}
            harmonicScan={strategyBundle.harmonicScan}
            customConfig={customConfig}
            onUpdateCustomConfig={handleUpdateCustomConfig}
            openPosition={openPosition}
            openPositionAnalysis={openPositionAnalysis}
            onSaveOpenPosition={handleSaveOpenPosition}
            onCloseOpenPosition={handleCloseOpenPosition}
            onSyncPaperToOpenPosition={handleSyncPaperToOpenPosition}
            chatMessages={chatMessages}
            chatLoading={chatLoading}
            chatError={chatError}
            onSendChat={handleSendChat}
            onClearChat={() => {
              setChatMessages([]);
              setChatError(null);
            }}
            onCopyLiveReport={handleCopyLiveReport}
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
              setCustomConfig(storage.getCustomStrategy());
              setOpenPosition(storage.getOpenPosition());
            }}
          />
        )}
        {tab === "brogs" && (
          <BroGsTab
            sourceMode={sourceMode}
            sourceLabel={sourceLabel}
            lastUpdatedWib={lastUpdatedWib}
            decision={decision}
            marketMap={marketMap}
            lifecycle={lifecycle}
            activeStrategyId={settings.selectedStrategy}
            evaluations={strategyBundle.evaluations}
            harmonicBest={strategyBundle.harmonicScan.best}
            openPosition={openPosition}
            openPositionAnalysis={openPositionAnalysis}
            messages={chatMessages}
            loading={chatLoading}
            error={chatError}
            onSendMessage={handleSendChat}
            onClearChat={() => {
              setChatMessages([]);
              setChatError(null);
            }}
            onCopyReport={handleCopyLiveReport}
          />
        )}
      </main>
    </div>
  );
};

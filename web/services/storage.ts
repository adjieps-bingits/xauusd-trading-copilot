import { createInitialLifecycle } from "../engine/lifecycle";
import { DEFAULT_TRADER_PROFILE } from "../engine/tpie";
import type {
  JournalEntry,
  LabCase,
  LifecycleState,
  SimTrade,
  TraderProfile,
} from "../engine/types";

export interface AppSettings {
  dataSource: "sample" | "csv" | "twelvedata";
  twelveDataKey: string;
  twelveDataSymbol: string;
  geminiKey: string;
  balance: number;
  sessionPnlPct: number;
  bigWinFlag: boolean;
}

const KEYS = {
  settings: "xaucopilot_settings_v1",
  profile: "xaucopilot_profile_v1",
  lifecycle: "xaucopilot_lifecycle_v1",
  trades: "xaucopilot_trades_v1",
  journal: "xaucopilot_journal_v1",
  labCases: "xaucopilot_lab_cases_v1",
};

export const DEFAULT_SETTINGS: AppSettings = {
  dataSource: "sample",
  twelveDataKey: "",
  twelveDataSymbol: "XAU/USD",
  geminiKey: "",
  balance: 300,
  sessionPnlPct: 0,
  bigWinFlag: false,
};

function readJson<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return fallback;
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

function writeJson<T>(key: string, value: T): void {
  localStorage.setItem(key, JSON.stringify(value));
}

export const storage = {
  getSettings: (): AppSettings => ({
    ...DEFAULT_SETTINGS,
    ...readJson<Partial<AppSettings>>(KEYS.settings, {}),
  }),
  saveSettings: (s: AppSettings) => writeJson(KEYS.settings, s),

  getProfile: (): TraderProfile => ({
    ...DEFAULT_TRADER_PROFILE,
    ...readJson<Partial<TraderProfile>>(KEYS.profile, {}),
  }),
  saveProfile: (p: TraderProfile) => writeJson(KEYS.profile, p),

  getLifecycle: (): LifecycleState => ({
    ...createInitialLifecycle(),
    ...readJson<Partial<LifecycleState>>(KEYS.lifecycle, {}),
  }),
  saveLifecycle: (l: LifecycleState) => writeJson(KEYS.lifecycle, l),

  getTrades: (): SimTrade[] => readJson<SimTrade[]>(KEYS.trades, []),
  saveTrades: (t: SimTrade[]) => writeJson(KEYS.trades, t),

  getJournal: (): JournalEntry[] => readJson<JournalEntry[]>(KEYS.journal, []),
  saveJournal: (j: JournalEntry[]) => writeJson(KEYS.journal, j),

  getLabCases: (): LabCase[] => readJson<LabCase[]>(KEYS.labCases, []),
  saveLabCases: (c: LabCase[]) => writeJson(KEYS.labCases, c),

  exportAllJson: (): string =>
    JSON.stringify(
      {
        exportedAt: new Date().toISOString(),
        settings: storage.getSettings(),
        profile: storage.getProfile(),
        lifecycle: storage.getLifecycle(),
        trades: storage.getTrades(),
        journal: storage.getJournal(),
        labCases: storage.getLabCases(),
      },
      null,
      2
    ),

  importAllJson: (raw: string): void => {
    const parsed = JSON.parse(raw);
    if (parsed.settings) storage.saveSettings(parsed.settings);
    if (parsed.profile) storage.saveProfile(parsed.profile);
    if (parsed.lifecycle) storage.saveLifecycle(parsed.lifecycle);
    if (Array.isArray(parsed.trades)) storage.saveTrades(parsed.trades);
    if (Array.isArray(parsed.journal)) storage.saveJournal(parsed.journal);
    if (Array.isArray(parsed.labCases)) storage.saveLabCases(parsed.labCases);
  },
};

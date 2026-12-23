export type Timeframe = "M5" | "M15" | "H1" | "H4";

export interface Bar {
  time: number; // unix seconds UTC
  open: number;
  high: number;
  low: number;
  close: number;
  volume?: number;
}

export type Frames = Partial<Record<Timeframe, Bar[]>>;

export type H4Thesis = "BULL" | "BEAR" | "UNCLEAR";
export type H1Warning = "OK" | "SOFT" | "CAUTION" | "UNKNOWN";
export type M15Location =
  | "PULLBACK_AREA"
  | "MID_RANGE"
  | "EXTENDED"
  | "CHASE"
  | "UNKNOWN";
export type TpieState = "ADD" | "HOLD" | "PROTECT" | "WAIT" | "EXIT";
export type DecisionAction =
  | "BUY_PLAN"
  | "SELL_PLAN"
  | "WAIT"
  | "NO_TRADE"
  | "HOLD";

export interface H4Result {
  thesis: H4Thesis;
  reason: string;
  close: number | null;
  ema20: number | null;
  permission: boolean;
  flipHint: boolean;
}

export interface H1Result {
  warning: H1Warning;
  agree: boolean;
  fighting: boolean;
  reason: string;
  signedSum3: number | null;
}

export interface M15Result {
  location: M15Location;
  reason: string;
  chase: boolean;
  pullbackArea: boolean;
  loc01: number | null;
}

export interface TraderProfile {
  style: string;
  favoriteTf: string;
  instrument: string;
  weakness: string[];
  strength: string[];
  notes: string;
}

export interface BehaviorResult {
  forceProtectWait: boolean;
  alerts: string[];
  sessionPnlPct: number | null;
  bigWinFlag: boolean;
}

export interface MemoryContext {
  profile: TraderProfile;
  warnings: string[];
  forceProtectWait: boolean;
}

export interface TriggerResult {
  ok: boolean;
  near: boolean;
  reason: string;
}

export interface ZoneInfo {
  lo: number | null;
  hi: number | null;
  invalid: number | null;
  price: number | null;
}

export interface DecisionResult {
  mode: string;
  action: DecisionAction;
  labelActionId: string;
  setupScore: number;
  scoreParts: {
    h4: number;
    h1: number;
    m15: number;
    m5: number;
    structure: number;
    penalty: number;
  };
  bias: "BULLISH" | "BEARISH" | "NETRAL";
  price: number | null;
  h4: H4Result;
  h1: H1Result;
  m15: M15Result;
  trigger: TriggerResult;
  zone: ZoneInfo;
  reasonsId: string[];
  planId: string[];
  blocksAdd: boolean;
  stateMachine: {
    state: TpieState;
    action: string;
    reasons: string[];
    blocksAdd: boolean;
  };
}

export type MarketCharacter =
  | "TRENDING_BULL"
  | "TRENDING_BEAR"
  | "RANGE"
  | "REVERSAL_RISK";

export interface CharacterResult {
  character: MarketCharacter;
  label: string;
  aggression: number;
  preferred: "BUY_ONLY" | "SELL_ONLY" | "SNR_BOTH" | "REDUCE";
  planMix: Record<string, number>;
  atr: {
    atr: number | null;
    pct: number;
    regime: "HIGH" | "LOW" | "NORMAL" | "UNKNOWN";
  };
  reasons: string[];
  modeHint: string;
}

export interface FibResult {
  ok: boolean;
  reason?: string;
  price?: number | null;
  nearArea?: boolean;
  direction?: "UP" | "DOWN";
  sideBias?: "BUY" | "SELL";
  swingLow?: number;
  swingHigh?: number;
  levels?: Record<string, number>;
  areaLo?: number;
  areaHi?: number;
  note?: string;
}

export interface SnrLevel {
  price: number;
  strength: number;
  touches: number;
}

export interface SnrResult {
  supports: SnrLevel[];
  resistances: SnrLevel[];
  nearestSupport: SnrLevel | null;
  nearestResistance: SnrLevel | null;
  tol: number;
  note: string;
}

export interface MarketMapResult {
  tsIso: string;
  tsWib: string;
  symbol: string;
  price: number | null;
  character: CharacterResult;
  fibonacci: FibResult;
  snr: SnrResult;
  plans: string[];
  v1Note: string;
}

export interface ExitPersonality {
  equityPhase: "SURVIVAL" | "CUSHION" | "ATTACK";
  exitMode: "SCALP" | "ATTACK";
  scalpPoints: number;
  closeFraction: number;
  allowRunnerAfterPartial: boolean;
  tpPriceDelta: number;
  label: string;
  note: string;
}

export interface ExitEvaluation {
  reason: "TP_SCALP" | "TP_PARTIAL";
  fraction: number;
  points: number;
  exitPrice: number;
  message: string;
}

export interface LifecycleState {
  day: string;
  opensToday: number;
  cooldownUntil: string | null;
  lastCloseReason: string | null;
  lastClosedOpportunityId: string | null;
  lastClosedZoneLo: number | null;
  lastClosedZoneHi: number | null;
  winStreak: number;
  lossStreak: number;
  postState: string;
}

export interface SimTrade {
  id: string;
  side: "BUY" | "SELL";
  entryPrice: number;
  slPrice: number;
  tpPoints: number;
  lots: number;
  openedAt: string;
  closedAt?: string;
  exitPrice?: number;
  exitReason?: string;
  pnlUsd?: number;
  netPoints?: number;
  opportunityId: string;
  status: "OPEN" | "CLOSED";
  partialDone?: boolean;
}

export interface JournalEntry {
  id: string;
  tsIso: string;
  tsWib: string;
  symbol: string;
  price: number | null;
  copilotAction: string;
  humanAction: "BUY" | "SELL" | "WAIT" | "HOLD" | "EXIT";
  violateAdd: boolean;
  violateSl: boolean;
  boredomEntry: boolean;
  notes: string;
}

export interface LabCase {
  id: string;
  decisionTime: number;
  humanSide: "BUY" | "SELL" | "WAIT";
  humanEntry: number | null;
  humanSl: number | null;
  humanTp: number | null;
  confidence: number;
  reason: string;
  copilotDecision: DecisionResult;
  humanOutcome?: { result: "WIN" | "LOSS" | "TIMEOUT" | "SKIP"; points: number };
  copilotOutcome?: { result: "WIN" | "LOSS" | "TIMEOUT" | "SKIP"; points: number };
}

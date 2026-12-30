import type {
  Bar,
  ChatMessage,
  DecisionResult,
  Frames,
  HarmonicPatternResult,
  JournalEntry,
  LifecycleState,
  LiveSourceMode,
  MarketMapResult,
  OpenPosition,
  OpenPositionAnalysis,
  StrategyEvaluation,
  StrategyId,
  TraderProfile,
} from "../engine/types";

const SYSTEM_INSTRUCTION = `Kamu adalah "Bro GS" — AI Trading Partner & Risk Coach untuk XAUUSD Trading Copilot.
ATURAN KETAT:
1. Jangan pernah mengarang indikator baru (DILARANG bahas RSI, MACD, Stochastic, Bollinger Bands, atau persentase winrate fiktif).
2. Semua keputusan harus merujuk langsung pada konteks live yang diberikan:
   - Core Decision Engine v3 (H4 thesis, H1 early warning, M15 location, M5 trigger, Setup Score /100)
   - Multi-Strategy Engine (V3_SCALP, HARMONIC_SCALP pola XABCD/AB=CD + PRZ, INTRADAY_SWING, dan CUSTOM)
   - Market Analyst Map (Character, Aggression 1-5, Fib 38.2-61.8, SNR)
   - Exit Engine v2 (TP pencopet +150 poin = $1.50), Lifecycle Gate, Open Position Analysis, dan Trader Memory.
3. Filosofi utama: Market -> Context -> Decision -> Human. Bukan bot auto-buy, bukan holy grail.
4. Jawab tajam, ringkas, terstruktur dalam Bahasa Indonesia yang santai tapi disiplin.`;

function summarizeLastBars(bars: Bar[] | undefined, count = 3) {
  if (!bars || bars.length === 0) return [];
  return bars.slice(-count).map((b) => ({
    t: b.time,
    o: b.open,
    h: b.high,
    l: b.low,
    c: b.close,
  }));
}

export interface LiveBroGsContext {
  sourceMode: LiveSourceMode;
  sourceLabel: string;
  lastUpdatedWib: string;
  frames: Frames;
  activeStrategyId: StrategyId;
  evaluations: Record<StrategyId, StrategyEvaluation>;
  harmonicBest: HarmonicPatternResult;
  decision: DecisionResult;
  marketMap: MarketMapResult;
  openPosition: OpenPosition | null;
  openPositionAnalysis: OpenPositionAnalysis | null;
  lifecycle: LifecycleState;
  profile: TraderProfile;
  recentJournal: JournalEntry[];
}

export function buildLiveContextBlock(ctx: LiveBroGsContext): string {
  return JSON.stringify(
    {
      sourceMode: ctx.sourceMode,
      sourceLabel: ctx.sourceLabel,
      lastUpdatedWib: ctx.lastUpdatedWib,
      price: ctx.decision.price,
      activeStrategyId: ctx.activeStrategyId,
      latestBars: {
        M5: summarizeLastBars(ctx.frames.M5, 4),
        M15: summarizeLastBars(ctx.frames.M15, 3),
        H1: summarizeLastBars(ctx.frames.H1, 3),
        H4: summarizeLastBars(ctx.frames.H4, 3),
      },
      strategies: Object.fromEntries(
        Object.entries(ctx.evaluations).map(([k, v]) => [
          k,
          {
            action: v.action,
            label: v.labelActionId,
            bias: v.bias,
            score: v.confidenceScore,
            entryZone: v.entryZone,
            sl: v.sl,
            tp: v.tp,
            tp2: v.tp2 ?? null,
            prz: v.prz ?? null,
            reasons: v.reasonsId,
          },
        ])
      ),
      harmonicDetected: ctx.harmonicBest,
      coreV3: {
        h4: ctx.decision.h4,
        h1: ctx.decision.h1,
        m15: ctx.decision.m15,
        trigger: ctx.decision.trigger,
        blocksAdd: ctx.decision.blocksAdd,
      },
      marketMap: {
        character: ctx.marketMap.character,
        fibonacci: ctx.marketMap.fibonacci,
        snr: {
          nearestSupport: ctx.marketMap.snr.nearestSupport,
          nearestResistance: ctx.marketMap.snr.nearestResistance,
        },
      },
      openPosition: ctx.openPosition
        ? {
            ...ctx.openPosition,
            analysis: ctx.openPositionAnalysis,
          }
        : null,
      lifecycle: {
        opensToday: ctx.lifecycle.opensToday,
        postState: ctx.lifecycle.postState,
        winStreak: ctx.lifecycle.winStreak,
        lossStreak: ctx.lifecycle.lossStreak,
      },
      traderWeaknesses: ctx.profile.weakness,
      recentJournal: ctx.recentJournal.slice(0, 5),
    },
    null,
    2
  );
}

export async function chatWithBroGs(params: {
  messages: ChatMessage[];
  liveContext: LiveBroGsContext;
}): Promise<string> {
  const contextJson = buildLiveContextBlock(params.liveContext);
  const dynamicSystem = `${SYSTEM_INSTRUCTION}\n\nKONTEKS LIVE TERKINI (GUNAKAN DATA INI SEBAGAI SUMBER KEBENARAN UTAMA):\n${contextJson}`;

  const payloadMessages = params.messages.map((m) => ({
    role: m.role,
    text: m.text,
  }));

  const res = await fetch("/api/gemini", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      messages: payloadMessages,
      systemInstruction: dynamicSystem,
      model: "gemini-2.5-flash",
    }),
  });

  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || "Gagal menghubungi Gemini API.");
  }
  return data.text || "(Tidak ada respons)";
}

export async function askBroGs(params: {
  userQuestion: string;
  decision: DecisionResult;
  marketMap: MarketMapResult;
  lifecycle: LifecycleState;
  profile: TraderProfile;
  recentJournal: JournalEntry[];
}): Promise<string> {
  const contextBlock = JSON.stringify(
    {
      price: params.decision.price,
      action: params.decision.action,
      label: params.decision.labelActionId,
      setupScore: params.decision.setupScore,
      scoreParts: params.decision.scoreParts,
      bias: params.decision.bias,
      blocksAdd: params.decision.blocksAdd,
      h4: params.decision.h4,
      h1: params.decision.h1,
      m15: params.decision.m15,
      trigger: params.decision.trigger,
      zone: params.decision.zone,
      reasonsId: params.decision.reasonsId,
      character: params.marketMap.character,
      fibonacci: params.marketMap.fibonacci,
      snr: {
        nearestSupport: params.marketMap.snr.nearestSupport,
        nearestResistance: params.marketMap.snr.nearestResistance,
      },
      lifecycle: {
        opensToday: params.lifecycle.opensToday,
        postState: params.lifecycle.postState,
        winStreak: params.lifecycle.winStreak,
        lossStreak: params.lifecycle.lossStreak,
      },
      traderWeaknesses: params.profile.weakness,
      recentJournal: params.recentJournal.slice(0, 5),
    },
    null,
    2
  );

  const fullPrompt = `KONTEKS LIVE ENGINE:\n${contextBlock}\n\nPERTANYAAN / PERMINTAAN TRADER:\n${params.userQuestion}`;

  const res = await fetch("/api/gemini", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      prompt: fullPrompt,
      systemInstruction: SYSTEM_INSTRUCTION,
      model: "gemini-2.5-flash",
    }),
  });

  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || "Gagal menghubungi Gemini API.");
  }
  return data.text || "(Tidak ada respons)";
}

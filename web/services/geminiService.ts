import type {
  DecisionResult,
  JournalEntry,
  LifecycleState,
  MarketMapResult,
  TraderProfile,
} from "../engine/types";

const SYSTEM_INSTRUCTION = `Kamu adalah "Bro GS" — AI Trading Partner & Risk Coach untuk XAUUSD Trading Copilot.
ATURAN KETAT:
1. Jangan pernah mengarang indikator baru (DILARANG bahas RSI, MACD, Stochastic, Bollinger Bands).
2. Semua keputusan harus merujuk langsung pada output Decision Engine v3 (H4 thesis, H1 early warning, M15 location, M5 trigger, Setup Score /100), Market Analyst Map (Character, Aggression 1-5, Fib, SNR), Exit Engine v2 (TP pencopet +150 poin = $1.50), Lifecycle Gate, dan Trader Memory.
3. Filosofi utama: Market -> Context -> Decision -> Human. Bukan bot auto-buy, bukan holy grail.
4. Jawab singkat, tajam, terstruktur dalam Bahasa Indonesia yang santai tapi disiplin.`;

export async function askBroGs(params: {
  userQuestion: string;
  decision: DecisionResult;
  marketMap: MarketMapResult;
  lifecycle: LifecycleState;
  profile: TraderProfile;
  recentJournal: JournalEntry[];
  apiKey?: string;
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
      apiKey: params.apiKey || undefined,
    }),
  });

  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || "Gagal menghubungi Gemini API.");
  }
  return data.text || "(Tidak ada respons)";
}

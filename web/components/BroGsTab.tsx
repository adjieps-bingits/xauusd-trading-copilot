import React, { useState } from "react";
import { Sparkles, Send } from "lucide-react";
import { askBroGs } from "../services/geminiService";
import type {
  DecisionResult,
  JournalEntry,
  LifecycleState,
  MarketMapResult,
  TraderProfile,
} from "../engine/types";

interface BroGsTabProps {
  decision: DecisionResult;
  marketMap: MarketMapResult;
  lifecycle: LifecycleState;
  profile: TraderProfile;
  journal: JournalEntry[];
  apiKey: string;
}

export const BroGsTab: React.FC<BroGsTabProps> = ({
  decision,
  marketMap,
  lifecycle,
  profile,
  journal,
  apiKey,
}) => {
  const [question, setQuestion] = useState("");
  const [reply, setReply] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runPrompt = async (promptText: string) => {
    setLoading(true);
    setError(null);
    try {
      const answer = await askBroGs({
        userQuestion: promptText,
        decision,
        marketMap,
        lifecycle,
        profile,
        recentJournal: journal,
        apiKey,
      });
      setReply(answer);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="grid-layout">
      <div className="card">
        <div className="card-header">
          <div>
            <span className="muted">GEMINI AI PARTNER (BRO GS)</span>
            <h2>Morning Brief & Setup Reviewer</h2>
          </div>
          <Sparkles size={24} className="text-amber" />
        </div>
        <p className="muted">
          Bro GS membaca langsung konteks H4/H1/M15/M5, Market Character,
          Lifecycle Gate, dan Trader Memory tanpa mengarang indikator baru.
        </p>

        <div className="btn-row">
          <button
            className="btn btn-primary"
            disabled={loading}
            onClick={() =>
              runPrompt(
                "Buatkan Morning / Session Briefing singkat berdasarkan kondisi XAUUSD saat ini, skenario A/B, dan peringatan risiko utama."
              )
            }
          >
            Morning Briefing
          </button>
          <button
            className="btn"
            disabled={loading}
            onClick={() =>
              runPrompt(
                "Review apakah setup saat ini layak entry atau wajib WAIT. Jelaskan dari sisi skor, zona, dan lifecycle gate."
              )
            }
          >
            Audit Setup Sekarang
          </button>
          <button
            className="btn"
            disabled={loading}
            onClick={() =>
              runPrompt(
                "Evaluasi pola disiplin saya dari Trader Memory & Journal terakhir. Apa jebakan psikologi yang harus saya hindari hari ini?"
              )
            }
          >
            Audit Psikologi & Journal
          </button>
        </div>

        <form
          className="chat-form"
          onSubmit={(e) => {
            e.preventDefault();
            if (question.trim()) runPrompt(question.trim());
          }}
        >
          <input
            type="text"
            placeholder="Tanya Bro GS soal struktur harga, zona invalidasi, atau disiplin..."
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
          />
          <button className="btn btn-primary" type="submit" disabled={loading}>
            <Send size={14} /> {loading ? "Mikir..." : "Tanya"}
          </button>
        </form>

        {error && <div className="alert alert-danger">{error}</div>}
        {reply && <pre className="ai-reply">{reply}</pre>}
      </div>
    </div>
  );
};

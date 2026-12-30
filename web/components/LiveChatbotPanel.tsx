import React, { useEffect, useRef, useState } from "react";
import { Sparkles, Send, Trash2, ClipboardCopy, Check } from "lucide-react";
import type { ChatMessage } from "../engine/types";

interface LiveChatbotPanelProps {
  messages: ChatMessage[];
  loading: boolean;
  error: string | null;
  onSendMessage: (text: string) => void;
  onClearChat: () => void;
  onCopyReport: () => Promise<boolean>;
  compact?: boolean;
}

const QUICK_PROMPTS: Array<{ label: string; prompt: string }> = [
  {
    label: "Analisis Setup Live",
    prompt:
      "Analisis Setup Live XAUUSD saat ini berdasarkan V3 Scalp, Harmonic, Intraday Swing, dan Market Map. Mana yang paling layak dijalankan dan apa syarat wait/entry-nya?",
  },
  {
    label: "Review Posisi Open Gw",
    prompt:
      "Review Posisi Open Gw sekarang: evaluasi floating poin, jarak SL/TP, arah H4/H1, serta apakah perlu HOLD, AMANKAN SL KE BEP, TAKE PARTIAL, atau WASPADA REVERSAL.",
  },
  {
    label: "Cari Peluang Harmonic M5/M15",
    prompt:
      "Bedah hasil scan Harmonic Pattern di M5 & M15 sekarang: cek kelayakan rasio XABCD / AB=CD, area PRZ, SL, TP1/TP2, dan keselarasan dengan H4.",
  },
  {
    label: "Saran Best Practice Strategi",
    prompt:
      "Berdasarkan karakter market, ATR regime, Lifecycle Gate, dan Trader Memory saya saat ini, apa saran best practice strategi & manajemen risiko terbaik untuk sesi ini?",
  },
];

export const LiveChatbotPanel: React.FC<LiveChatbotPanelProps> = ({
  messages,
  loading,
  error,
  onSendMessage,
  onClearChat,
  onCopyReport,
  compact = true,
}) => {
  const [input, setInput] = useState("");
  const [copied, setCopied] = useState(false);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [messages.length, loading]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || loading) return;
    setInput("");
    onSendMessage(trimmed);
  };

  const handleCopy = async () => {
    const ok = await onCopyReport();
    if (ok) {
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    }
  };

  return (
    <aside
      className={compact ? "card chat-panel" : "card chat-panel chat-panel-wide"}
      data-testid="live-chatbot-panel"
    >
      <div className="card-header" style={{ marginBottom: 8 }}>
        <div>
          <span className="muted">IN-APP AI PARTNER (MULTI-TURN)</span>
          <h3 style={{ margin: "2px 0 0", display: "flex", alignItems: "center", gap: 6 }}>
            <Sparkles size={16} className="text-amber" /> Bro GS Live Assistant
          </h3>
        </div>
        <div style={{ display: "flex", gap: 6 }}>
          {messages.length > 0 && (
            <button
              type="button"
              className="btn btn-sm"
              onClick={onClearChat}
              title="Reset percakapan"
              disabled={loading}
            >
              <Trash2 size={13} />
            </button>
          )}
        </div>
      </div>

      <button
        type="button"
        className="btn btn-sm copy-report-btn"
        onClick={handleCopy}
        data-testid="copy-live-report-btn"
      >
        {copied ? <Check size={14} /> : <ClipboardCopy size={14} />}
        {copied
          ? "Live Report Disalin ke Clipboard!"
          : "Copy Live Report (for Bro AG)"}
      </button>

      <div className="quick-prompts">
        {QUICK_PROMPTS.map((q) => (
          <button
            key={q.label}
            type="button"
            className="btn btn-sm quick-prompt-btn"
            disabled={loading}
            onClick={() => onSendMessage(q.prompt)}
          >
            {q.label}
          </button>
        ))}
      </div>

      <div className="chat-messages" data-testid="chat-messages-list">
        {messages.length === 0 ? (
          <div className="chat-empty">
            <p className="muted" style={{ margin: 0 }}>
              Siap bantu! Klik salah satu <strong>Quick Prompt</strong> di atas
              atau tanya langsung. Bro GS otomatis membaca live candle, 4
              strategi, Harmonic PRZ, Market Map, dan Open Position kamu.
            </p>
          </div>
        ) : (
          messages.map((msg) => (
            <div
              key={msg.id}
              className={
                msg.role === "user"
                  ? "chat-bubble chat-bubble-user"
                  : "chat-bubble chat-bubble-assistant"
              }
            >
              <div className="chat-meta">
                <span>{msg.role === "user" ? "Adjie" : "Bro GS"}</span>
                <span>{msg.tsWib}</span>
              </div>
              <div className="chat-text">{msg.text}</div>
            </div>
          ))
        )}
        {loading && (
          <div className="chat-bubble chat-bubble-loading">
            <div className="chat-meta">
              <span>Bro GS</span>
              <span>menganalisis live context...</span>
            </div>
            <div className="chat-text muted">Sedang membaca struktur & risiko...</div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {error && <div className="alert alert-danger">{error}</div>}

      <form className="chat-form" onSubmit={handleSubmit}>
        <input
          type="text"
          placeholder="Tanya Bro GS soal setup..."
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={loading}
          data-testid="live-chat-input"
        />
        <button
          className="btn btn-primary btn-sm"
          type="submit"
          disabled={loading || !input.trim()}
          data-testid="live-chat-send-btn"
        >
          <Send size={14} /> Kirim
        </button>
      </form>
    </aside>
  );
};

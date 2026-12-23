import React, { useState } from "react";
import { Download, Upload, Plus } from "lucide-react";
import type { JournalEntry, TraderProfile } from "../engine/types";
import type { AppSettings } from "../services/storage";

interface MemoryJournalTabProps {
  profile: TraderProfile;
  settings: AppSettings;
  journal: JournalEntry[];
  copilotAction: string;
  currentPrice: number | null;
  onSaveProfile: (p: TraderProfile) => void;
  onUpdateSettings: (s: AppSettings) => void;
  onAddJournal: (entry: Omit<JournalEntry, "id" | "tsIso" | "tsWib">) => void;
  onExportJson: () => void;
  onImportJson: (raw: string) => void;
}

export const MemoryJournalTab: React.FC<MemoryJournalTabProps> = ({
  profile,
  settings,
  journal,
  copilotAction,
  currentPrice,
  onSaveProfile,
  onUpdateSettings,
  onAddJournal,
  onExportJson,
  onImportJson,
}) => {
  const [humanAction, setHumanAction] =
    useState<JournalEntry["humanAction"]>("WAIT");
  const [violateAdd, setViolateAdd] = useState(false);
  const [violateSl, setViolateSl] = useState(false);
  const [boredomEntry, setBoredomEntry] = useState(false);
  const [notes, setNotes] = useState("");
  const [weaknessInput, setWeaknessInput] = useState(
    profile.weakness.join(", ")
  );

  const handleSubmitJournal = (e: React.FormEvent) => {
    e.preventDefault();
    onAddJournal({
      symbol: "XAUUSD",
      price: currentPrice,
      copilotAction,
      humanAction,
      violateAdd,
      violateSl,
      boredomEntry,
      notes,
    });
    setNotes("");
    setViolateAdd(false);
    setViolateSl(false);
    setBoredomEntry(false);
  };

  const handleSaveWeakness = () => {
    const list = weaknessInput
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    onSaveProfile({ ...profile, weakness: list });
  };

  const handleImportFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    file.text().then(onImportJson);
  };

  const n = journal.length;
  const vAdd = journal.filter((j) => j.violateAdd).length;
  const vSl = journal.filter((j) => j.violateSl).length;
  const vBor = journal.filter((j) => j.boredomEntry).length;

  return (
    <div className="grid-layout">
      <div className="two-col">
        <div className="card">
          <h3>Trader Memory & Behavioral Guard</h3>
          <div className="form-grid">
            <label>
              Modal / Balance ($)
              <input
                type="number"
                value={settings.balance}
                onChange={(e) =>
                  onUpdateSettings({
                    ...settings,
                    balance: Number(e.target.value) || 0,
                  })
                }
              />
            </label>
            <label>
              Session PnL (%)
              <input
                type="number"
                value={settings.sessionPnlPct}
                onChange={(e) =>
                  onUpdateSettings({
                    ...settings,
                    sessionPnlPct: Number(e.target.value) || 0,
                  })
                }
              />
            </label>
          </div>
          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={settings.bigWinFlag}
              onChange={(e) =>
                onUpdateSettings({ ...settings, bigWinFlag: e.target.checked })
              }
            />
            <span>
              Big Win Flag ON (Jan-29 patch: paksa PROTECT → WAIT, blok ADD)
            </span>
          </label>
          <label className="full-width">
            Profile Weaknesses (pisahkan koma)
            <input
              type="text"
              value={weaknessInput}
              onChange={(e) => setWeaknessInput(e.target.value)}
            />
          </label>
          <div className="btn-row">
            <button className="btn btn-primary" onClick={handleSaveWeakness}>
              Simpan Profile
            </button>
            <button className="btn" onClick={onExportJson}>
              <Download size={14} /> Export Backup JSON
            </button>
            <label className="btn">
              <Upload size={14} /> Import JSON
              <input
                type="file"
                accept=".json"
                hidden
                onChange={handleImportFile}
              />
            </label>
          </div>
        </div>

        <div className="card">
          <h3>Catat Journal Disiplin</h3>
          <form onSubmit={handleSubmitJournal}>
            <label className="full-width">
              Aksi Human
              <select
                value={humanAction}
                onChange={(e) =>
                  setHumanAction(e.target.value as JournalEntry["humanAction"])
                }
              >
                <option value="WAIT">WAIT (Disiplin)</option>
                <option value="BUY">BUY</option>
                <option value="SELL">SELL</option>
                <option value="HOLD">HOLD</option>
                <option value="EXIT">EXIT</option>
              </select>
            </label>
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={violateAdd}
                onChange={(e) => setViolateAdd(e.target.checked)}
              />
              <span>Violate ADD (tambah posisi tanpa izin)</span>
            </label>
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={violateSl}
                onChange={(e) => setViolateSl(e.target.checked)}
              />
              <span>Violate SL (geser/hapus SL)</span>
            </label>
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={boredomEntry}
                onChange={(e) => setBoredomEntry(e.target.checked)}
              />
              <span>Boredom / FOMO Entry</span>
            </label>
            <label className="full-width">
              Catatan
              <input
                type="text"
                placeholder="Kenapa ambil/skip setup ini?"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
            </label>
            <button type="submit" className="btn btn-primary">
              <Plus size={14} /> Simpan ke Journal
            </button>
          </form>
        </div>
      </div>

      <div className="card">
        <h3>Statistik Pelanggaran ({n} entries)</h3>
        <div className="metrics-row">
          <div className="metric">
            <span className="metric-label">Violate ADD</span>
            <span className="metric-val">{vAdd}</span>
          </div>
          <div className="metric">
            <span className="metric-label">Violate SL</span>
            <span className="metric-val">{vSl}</span>
          </div>
          <div className="metric">
            <span className="metric-label">Boredom/FOMO</span>
            <span className="metric-val">{vBor}</span>
          </div>
        </div>
        {journal.slice(0, 8).map((j) => (
          <div key={j.id} className="mini-trade-row">
            <span>
              {j.tsWib} · Human: <strong>{j.humanAction}</strong> (Copilot:{" "}
              {j.copilotAction})
            </span>
            <span className="muted">{j.notes || "-"}</span>
          </div>
        ))}
      </div>
    </div>
  );
};

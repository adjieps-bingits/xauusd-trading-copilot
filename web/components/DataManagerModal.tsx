import React, { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  FileSpreadsheet,
  RotateCcw,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import {
  formatWib,
  parseAndValidateOhlcv,
  type CsvParseReport,
} from "../engine/dataFeed";
import type { Frames } from "../engine/types";
import type { StoredDataset } from "../services/barStore";

interface DataManagerModalProps {
  open: boolean;
  onClose: () => void;
  activeSourceLabel: string;
  activeFrames: Frames;
  storedDataset: StoredDataset | null;
  onApplyParsedDataset: (report: CsvParseReport, fileName: string) => Promise<void>;
  onLoadStoredDataset: () => void;
  onResetToSample: () => void;
  onClearStoredDataset: () => Promise<void>;
}

export const DataManagerModal: React.FC<DataManagerModalProps> = ({
  open,
  onClose,
  activeSourceLabel,
  activeFrames,
  storedDataset,
  onApplyParsedDataset,
  onLoadStoredDataset,
  onResetToSample,
  onClearStoredDataset,
}) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [parsing, setParsing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [preview, setPreview] = useState<{
    fileName: string;
    fileSizeBytes: number;
    report: CsvParseReport;
  } | null>(null);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const processFile = async (file: File) => {
    setError(null);
    setStatusMsg(null);
    setParsing(true);
    try {
      const text = await file.text();
      const report = parseAndValidateOhlcv(text);
      setPreview({
        fileName: file.name,
        fileSizeBytes: file.size,
        report,
      });
    } catch (err) {
      setPreview(null);
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setParsing(false);
    }
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      await processFile(file);
    }
    e.target.value = "";
  };

  const handleDrop = async (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) {
      await processFile(file);
    }
  };

  const handleConfirmLoad = async () => {
    if (!preview) return;
    setSaving(true);
    setError(null);
    try {
      await onApplyParsedDataset(preview.report, preview.fileName);
      setPreview(null);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  const handleResetSampleClick = () => {
    setError(null);
    onResetToSample();
    setStatusMsg("Sumber data aktif dikembalikan ke Sample XAUUSD default.");
  };

  const handleClearDbClick = async () => {
    setError(null);
    try {
      await onClearStoredDataset();
      setStatusMsg("Dataset tersimpan di IndexedDB berhasil dihapus.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const activeM5 = activeFrames.M5 ?? [];
  const activeM15 = activeFrames.M15 ?? [];
  const activeH1 = activeFrames.H1 ?? [];
  const activeH4 = activeFrames.H4 ?? [];
  const activeBase = activeM5.length > 0 ? activeM5 : activeM15;
  const activeStart =
    activeBase.length > 0 ? formatWib(activeBase[0].time) : "—";
  const activeEnd =
    activeBase.length > 0
      ? formatWib(activeBase[activeBase.length - 1].time)
      : "—";

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="modal-panel"
        role="dialog"
        aria-modal="true"
        aria-labelledby="data-manager-title"
      >
        <div className="card-header">
          <div>
            <span className="muted">DATA MANAGER & INDEXEDDB PERSISTENCE</span>
            <h2 id="data-manager-title" style={{ margin: "4px 0 0" }}>
              Kelola Sumber Data XAUUSD
            </h2>
          </div>
          <button
            type="button"
            className="btn btn-sm"
            aria-label="Tutup Data Manager"
            onClick={onClose}
          >
            <X size={16} /> Tutup
          </button>
        </div>

        <div className="card" style={{ marginBottom: 14 }}>
          <div className="card-header" style={{ marginBottom: 8 }}>
            <h3 style={{ margin: 0 }}>Status Dataset Aktif</h3>
            <span className="badge badge-hold">{activeSourceLabel}</span>
          </div>
          <div className="metrics-row">
            <div className="metric">
              <span className="metric-label">M5 Bars</span>
              <span className="metric-val">{activeM5.length}</span>
            </div>
            <div className="metric">
              <span className="metric-label">M15 Bars</span>
              <span className="metric-val">{activeM15.length}</span>
            </div>
            <div className="metric">
              <span className="metric-label">H1 Bars</span>
              <span className="metric-val">{activeH1.length}</span>
            </div>
            <div className="metric">
              <span className="metric-label">H4 Bars</span>
              <span className="metric-val">{activeH4.length}</span>
            </div>
          </div>
          <p className="muted" style={{ margin: "4px 0 8px" }}>
            Rentang Aktif: <strong>{activeStart}</strong> →{" "}
            <strong>{activeEnd}</strong>
          </p>

          {storedDataset ? (
            <div className="alert alert-ok" style={{ marginBottom: 8 }}>
              <Database size={16} />
              <span>
                Tersimpan di IndexedDB: <strong>{storedDataset.fileName}</strong>{" "}
                ({storedDataset.barCount.toLocaleString("id-ID")} bar{" "}
                {storedDataset.detectedTf}, {storedDataset.startWib} →{" "}
                {storedDataset.endWib})
              </span>
            </div>
          ) : (
            <p className="muted" style={{ margin: "4px 0 8px" }}>
              Belum ada dataset CSV/TSV tersimpan di IndexedDB.
            </p>
          )}

          <div className="btn-row">
            {storedDataset && !activeSourceLabel.includes(storedDataset.fileName) && (
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  onLoadStoredDataset();
                  setStatusMsg(
                    `Memuat ulang ${storedDataset.fileName} dari IndexedDB.`
                  );
                }}
              >
                <Database size={14} /> Muat Data Tersimpan
              </button>
            )}
            <button
              type="button"
              className="btn"
              onClick={handleResetSampleClick}
            >
              <RotateCcw size={14} /> Reset ke Sample Default
            </button>
            <button
              type="button"
              className="btn btn-danger"
              disabled={!storedDataset}
              onClick={handleClearDbClick}
            >
              <Trash2 size={14} /> Hapus Data Tersimpan
            </button>
          </div>
        </div>

        <div
          className={dragging ? "dropzone dropzone-active" : "dropzone"}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
        >
          <FileSpreadsheet size={28} className="text-amber" />
          <div>
            <strong>Drag & Drop file CSV / TSV / TXT ke sini</strong>
            <p className="muted" style={{ margin: "4px 0 10px" }}>
              Mendukung export MT5 (<code>&lt;DATE&gt;\t&lt;TIME&gt;\t&lt;OPEN&gt;...</code>)
              maupun standar (<code>datetime,open,high,low,close,volume</code>).
              Auto-detect M1 / M5 / M15 dan auto-resample ke M5/M15/H1/H4.
            </p>
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv,.tsv,.txt"
              hidden
              onChange={handleFileChange}
            />
            <button
              type="button"
              className="btn btn-primary"
              disabled={parsing}
              onClick={() => fileInputRef.current?.click()}
            >
              <Upload size={14} />{" "}
              {parsing ? "Memvalidasi file..." : "Pilih File CSV / TSV"}
            </button>
          </div>
        </div>

        {statusMsg && (
          <div className="alert alert-ok">
            <CheckCircle2 size={16} />
            <span>{statusMsg}</span>
          </div>
        )}

        {error && (
          <div className="alert alert-danger">
            <AlertTriangle size={16} />
            <span>{error}</span>
          </div>
        )}

        {preview && (
          <div className="card preview-card" style={{ marginTop: 14 }}>
            <div className="card-header">
              <div>
                <span className="muted">DATA PREVIEW & VALIDATION REPORT</span>
                <h3 style={{ margin: "4px 0 0" }}>{preview.fileName}</h3>
              </div>
              <span className="badge badge-wait">
                Terdeteksi: {preview.report.detectedTf}
              </span>
            </div>

            <div className="metrics-row">
              <div className="metric">
                <span className="metric-label">Bar Valid</span>
                <span className="metric-val">
                  {preview.report.validCount.toLocaleString("id-ID")}
                </span>
              </div>
              <div className="metric">
                <span className="metric-label">Resampled M5</span>
                <span className="metric-val">
                  {preview.report.frames.M5?.length ?? 0}
                </span>
              </div>
              <div className="metric">
                <span className="metric-label">Resampled M15 / H1</span>
                <span className="metric-val">
                  {preview.report.frames.M15?.length ?? 0} /{" "}
                  {preview.report.frames.H1?.length ?? 0}
                </span>
              </div>
              <div className="metric">
                <span className="metric-label">Bar H4 (Min 25)</span>
                <span
                  className={
                    preview.report.h4Warning
                      ? "metric-val text-red"
                      : "metric-val text-green"
                  }
                >
                  {preview.report.h4Count}
                </span>
              </div>
            </div>

            <div className="kv-list">
              <div>
                <span>Rentang Awal (WIB)</span>
                <strong>{preview.report.startWib}</strong>
              </div>
              <div>
                <span>Rentang Akhir (WIB)</span>
                <strong>{preview.report.endWib}</strong>
              </div>
              <div>
                <span>Ukuran File / Duplikat / Skip</span>
                <strong>
                  {(preview.fileSizeBytes / 1024).toFixed(1)} KB ·{" "}
                  {preview.report.duplicateCount} dup ·{" "}
                  {preview.report.skippedRows} skip
                </strong>
              </div>
            </div>

            {preview.report.h4Warning && (
              <div className="alert alert-danger">
                <AlertTriangle size={16} />
                <span>
                  Peringatan H4 &lt; 25 bar ({preview.report.h4Count} bar):{" "}
                  <code>evaluateH4()</code> butuh minimal 25 bar H4 (~5 hari
                  data) agar thesis BULL/BEAR aktif.
                </span>
              </div>
            )}

            {preview.report.warnings
              .filter((w) => !w.includes("evaluateH4"))
              .map((w, idx) => (
                <div key={idx} className="alert alert-warn">
                  <AlertTriangle size={16} />
                  <span>{w}</span>
                </div>
              ))}

            <div className="btn-row">
              <button
                type="button"
                className="btn btn-primary"
                disabled={saving}
                onClick={handleConfirmLoad}
              >
                <CheckCircle2 size={14} />{" "}
                {saving
                  ? "Menyimpan ke IndexedDB..."
                  : "Terapkan & Simpan ke IndexedDB"}
              </button>
              <button
                type="button"
                className="btn"
                disabled={saving}
                onClick={() => setPreview(null)}
              >
                Batal Preview
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

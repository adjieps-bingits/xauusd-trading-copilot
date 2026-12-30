import type { DetectedInputTf } from "../engine/dataFeed";
import type { Frames } from "../engine/types";

export interface StoredDataset {
  id: "active_dataset";
  sourceLabel: string;
  fileName: string;
  detectedTf: DetectedInputTf;
  barCount: number;
  m15Count: number;
  h1Count: number;
  h4Count: number;
  startWib: string;
  endWib: string;
  savedAtIso: string;
  frames: Frames;
}

const DB_NAME = "xaucopilot_db_v1";
const DB_VERSION = 1;
const STORE_NAME = "datasets";
const ACTIVE_KEY = "active_dataset";

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === "undefined") {
      reject(new Error("IndexedDB tidak tersedia di browser ini."));
      return;
    }
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, { keyPath: "id" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () =>
      reject(req.error || new Error("Gagal membuka IndexedDB."));
  });
}

export async function saveStoredDataset(dataset: StoredDataset): Promise<void> {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    tx.objectStore(STORE_NAME).put({ ...dataset, id: ACTIVE_KEY });
    tx.oncomplete = () => {
      db.close();
      resolve();
    };
    tx.onerror = () => {
      const err = tx.error || new Error("Gagal menyimpan dataset ke IndexedDB.");
      db.close();
      reject(err);
    };
  });
}

export async function loadStoredDataset(): Promise<StoredDataset | null> {
  if (typeof indexedDB === "undefined") return null;
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readonly");
    const req = tx.objectStore(STORE_NAME).get(ACTIVE_KEY);
    req.onsuccess = () => {
      db.close();
      resolve((req.result as StoredDataset | undefined) ?? null);
    };
    req.onerror = () => {
      const err = req.error || new Error("Gagal membaca IndexedDB.");
      db.close();
      reject(err);
    };
  });
}

export async function clearStoredDataset(): Promise<void> {
  if (typeof indexedDB === "undefined") return;
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    tx.objectStore(STORE_NAME).delete(ACTIVE_KEY);
    tx.oncomplete = () => {
      db.close();
      resolve();
    };
    tx.onerror = () => {
      const err = tx.error || new Error("Gagal menghapus data dari IndexedDB.");
      db.close();
      reject(err);
    };
  });
}

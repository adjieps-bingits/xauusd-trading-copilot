# XAUUSD Time–Price Intelligence Engine & Trading Copilot

**Status:** Refactored for **Web (React + TypeScript + Vite + Gemini AI)** & **Google Cloud Run** deployment via Google AI Studio, while preserving the original Python research & MT5 engine in `src/`.

> **Philosophy:** `Market → Context → Decision → Human`  
> This is **NOT** an auto-trading holy-grail bot and **NOT** an indicator soup. It is a disciplined **Trading Operating System** for XAUUSD (`M5`/`M15`/`H1`/`H4`).

---

## 1. Architecture Overview (For Google AI Studio / Bro GS)

When continuing or modifying this project in **Google AI Studio**, follow these strict domain rules:

1. **Single Brain Rule:** `Kartu Aksi Live` and `Trading Lab` MUST share the exact same deterministic decision engine (`computeDecision` in `web/engine/decisionV3.ts`). Never create a second conflicting signal brain.
2. **Forbidden Indicators:** Do **NOT** add RSI, MACD, Stochastic, Bollinger Bands, or ML win-probability percentages. Setup Score (`0–100`) is a **checklist quality score**, not a winrate prediction.
3. **Core Trading Rules:**
   - **H4 Thesis:** `close` vs `EMA(20)` → `BULL` / `BEAR` / `UNCLEAR` (permission only, not entry).
   - **H1 Early Warning:** 3-bar signed body sum normalized by 14-bar ATR → detects `OK` / `SOFT` / `CAUTION` (`fighting` H4).
   - **M15 Location:** 20-bar range position (`loc01`) → `PULLBACK_AREA` / `MID_RANGE` / `EXTENDED` / `CHASE` (anti-FOMO).
   - **M5 Trigger:** Bullish/bearish rejection wick (`>= 35%` of bar range) or reclaim of previous bar high/low.
   - **Entry Gate:** `BUY_PLAN` / `SELL_PLAN` only fires when `H4` is clear, not `fighting`, not `chase`, `M15 == PULLBACK_AREA`, `M5` trigger is `ok`, `setupScore >= 70`, and not blocked by `Trader Memory`.
   - **Exit Engine v2 (TP Pencopet):** `1 point = 0.01` XAUUSD price. `SURVIVAL` (`<$500`) and `CUSHION` close 100% at **+150 points** (`+1.50` price). `ATTACK` (`CUSHION` + `aggression >= 4` + strong trend) closes 50% at `+150` points and lets the rest run.
   - **Lifecycle Gate:** Enforces post-trade cooldown (`45 min` normal, `15 min` strong trend / post-SL), `DAILY_OPEN_CAP = 6`, and zone lock (`±0.50` release buffer per `opportunityId`).
   - **Trader Memory:** `bigWinFlag` or `sessionPnlPct >= 50%` forces `PROTECT → WAIT` and blocks `ADD` (Jan-29 overconfidence protection).

---

## 2. Project Layout

### Web App (React + TypeScript + Vite — Root & `web/`)
```text
├── index.html                  # Vite entry point (/web/main.tsx)
├── package.json                # React 19, Vite 6, TypeScript, @google/genai, lightweight-charts, express
├── tsconfig.json               # TypeScript config (includes web/)
├── vite.config.ts              # Vite bundler + /api proxy to :8080
├── server.js                   # Production Express server (serves dist/ + /api/gemini proxy)
├── Dockerfile                  # Multi-stage Node 20 Alpine container for Google Cloud Run (PORT=8080)
├── .env.example                # Environment variable template (GEMINI_API_KEY=)
└── web/
    ├── main.tsx                # React DOM mount
    ├── App.tsx                 # Main shell, 5 tabs, Paper Simulator, CSV & TwelveData feed
    ├── styles.css              # Dark trading-desk theme
    ├── engine/                 # 1:1 TypeScript port of src/xaucopilot/
    │   ├── types.ts            # Shared interfaces (Bar, Frames, DecisionResult, MarketMapResult, etc.)
    │   ├── tpie.ts             # H4 thesis, H1 warning, M15 location, behavior engine, state machine
    │   ├── decisionV3.ts       # computeDecision() — Setup Score /100, M5 trigger, zones, ID labels
    │   ├── analyst.ts          # Market Character, Aggression 1-5, Fibonacci 38.2/50/61.8, SNR clusters
    │   ├── exitEngine.ts       # Exit Engine v2 (SURVIVAL / CUSHION / ATTACK +150 pts)
    │   ├── lifecycle.ts        # Cooldowns, daily cap, zone lock, opportunityId
    │   ├── lifecycleHelper.ts  # Strong-trend helper for cooldown selection
    │   └── dataFeed.ts         # Built-in XAUUSD sample generator, MT5/Dukascopy CSV parser, TwelveData API
    ├── services/
    │   ├── storage.ts          # LocalStorage persistence + JSON Export/Import backup
    │   └── geminiService.ts    # Calls /api/gemini with strict XAUUSD Copilot system instructions
    └── components/
        ├── CandleChart.tsx     # TradingView Lightweight Charts v4 candlestick + zone/SL/TP lines
        ├── ActionCardTab.tsx   # Live Action Card, Score breakdown, Lifecycle Gate & Paper Simulator
        ├── MarketMapTab.tsx    # Daily Market Map (Character, Aggression, Fib, SNR)
        ├── TradingLabTab.tsx   # No-peek M5 historical replay (Human vs Copilot scoring)
        ├── MemoryJournalTab.tsx# Trader Profile weaknesses, discipline journal, violation stats
        └── BroGsTab.tsx        # Gemini AI Partner (Morning Brief, Setup Audit, Psychology Audit)
```

### Legacy / Local Python Research & MT5 Engine (`src/` & `scripts/`)
- `src/xaucopilot/` — Original Python Copilot + Exness MetaTrader 5 IPC poller (`MetaTrader5`), SQLite DB, and Streamlit UI.
- `src/tpie/` — Offline M15 quant research pipeline (XGBoost, ablation, walk-forward, Skyfield astro).
- `src/strategies/personas/` — Franz & Adjie strategy persona simulations.
- `docs/` — Original architecture specs and trading playbooks.

---

## 3. Running Locally (Web App)

```bash
npm install
# Optional: create .env with GEMINI_API_KEY=your_key
npm run dev
```

For production build & server test:
```bash
npm run build
npm start
```

---

## 4. Deploying to Google Cloud Run (via Google AI Studio or GitHub CI/CD)

### Option A: One-Click from Google AI Studio
1. Import this GitHub repository in **Google AI Studio (Build)**.
2. Click **Deploy to Cloud Run** and select your Google Cloud Project (with billing enabled).
3. Set `GEMINI_API_KEY` in the Cloud Run environment variables.

### Option B: Continuous Deployment via Cloud Run Console
1. Open **Google Cloud Run** → **Create Service** → **Continuously deploy from a repository**.
2. Connect `adjieps-bingits/xauusd-trading-copilot` (branch `main`).
3. Build Type: **Dockerfile** (`PORT=8080` is pre-configured).
4. Add `GEMINI_API_KEY` under **Variables & Secrets** so `/api/gemini` runs server-side without exposing your key in the browser bundle.

---

## 5. Data Sources in the Web App

1. **Built-in Sample XAUUSD:** Loads automatically on startup (2,400 M5 bars resampled to M15/H1/H4) so all tabs work immediately.
2. **Upload CSV:** Click **Upload M5 CSV** in the top bar (supports comma or tab-separated MT5/Dukascopy exports with `datetime,open,high,low,close,volume`).
3. **TwelveData Live API (Optional):** Add your TwelveData API key in **Settings** and click **Sync TwelveData** to pull live `XAU/USD` M5/M15/H1/H4 bars.

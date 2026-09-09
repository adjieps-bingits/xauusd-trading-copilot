# Learnings — trial & error log

Append-only. Satu entry per eksperimen bermakna. Format:

```
## YYYY-MM-DD — <tag>
- Hypothesis:
- Change:
- Result (key numbers):
- Decision / next:
```

---

## 2026-09-07 — loose_label_atr0p5 (retrospective)

- Hypothesis: ATR×0.5 + first-touch reversal cukup sebagai target klasifikasi.
- Change: `atr_multiple=0.5` (default awal).
- Result: `y_reversal_rate ≈ 84%` → accuracy ~84% **misleading**. Best test AUC Model C ≈ **0.596**. Fib/Gann sedikit. Backtest trading **FAIL** (equity hancur setelah spread).
- Decision: label terlalu “mudah”; tighten ATR multiple + approach filter.

## 2026-09-07 — tight_label_atr1p5 (current gold)

- Hypothesis: reversal yang lebih jarang / meaningful → AUC & trade policy lebih jujur.
- Change: `atr_multiple=1.5`, `approach_bars=12`, `approach_min_atr=0.5`, `label_flat_approach=false`, `backtest.min_probability=0.55`.
- Result: rate ≈ **43%**; best test AUC **C ≈ 0.645**; backtest masih **FAIL** (PF≈0.91, return≈−48%, maxDD≈52%, trades≈1267).
- Decision: model predictive sedikit naik, **belum ada edge trading**. Next: policy filters (confluence / min_prob lebih ketat / arah `y_reversal_dir`) — **satu knobs per research run**, pakai journal.

## 2026-09-07 — refresh_wf_after_tighten

- Hypothesis: re-run full pass so walk-forward matches ATR×1.5 labels.
- Change: `research` full (label+ablation+WF+backtest); config unchanged.
- Result: rate 43.9%; best AUC still **C 0.645**; WF AUC mean **0.660** (was stale 0.603), WF acc **62%** (was fake ~84%). Backtest **identical FAIL** (PF 0.913, −47.8%, DD 52%). Autopsy: proba 0.65–0.75 loses hardest; ≥0.75 small but +PnL (n=51).
- Decision / next: **no deploy**. Next run = `bt_minprob_075` (policy only). Avoid blind min_prob=0.65.

## 2026-09-07 — bt_minprob_075 (INVALID / no-op)

- Hypothesis: only trade when proba ≥ 0.75.
- Change: **none** — tag/notes said 0.75 but `config` + snapshot still `min_probability: 0.55`; trades=1267 identical to prior FAIL.
- Result: not a real trial. Marked invalid in journal.
- Decision / next: re-run with override: `--min-probability 0.75` (config now also set to 0.75).

## 2026-09-07 — bt_minprob_075_v2

- Hypothesis: only trade when model proba ≥ 0.75 (from autopsy bucket).
- Change: `--min-probability 0.75` (config snapshot confirms 0.75). Policy-only; same Model C.
- Result: trades **82** (was 1267). WR **47.6%**, PF **1.31**, return **+14.4%**, maxDD **6.1%** → journal **GATE=PASS**. Almost all **SHORT** (79/82). Half-split both PF>1.2. Months mixed (Apr/Jul/Aug weak).
- Caveats: threshold chosen from **same test autopsy** (selection bias). n=82 kecil. Side skew. Not yet validated on valid-2024/25 or alternate threshold grid.
- Decision / next: treat as **hypothesis worth stress-testing**, not deploy. Next: (1) backtest same policy on **valid** split, (2) grid 0.72/0.75/0.78 without cherry-pick, (3) block same-bar re-entry clusters.

## 2026-09-07 — bt_minprob_078

- Hypothesis: sensitivity — if 0.75 was cherry-pick, 0.78 should not also look good (or collapse).
- Change: `--min-probability 0.78` (confirmed in summary).
- Result: **41 trades**, WR 48.8%, PF **1.38**, return **+8.3%**, DD **5.9%** → GATE=PASS. Almost all SHORT (40/1). Overlap 21/41 with 0.75 set (subset). **Fragile:** Jan WR 0% (−497); first-half PF **0.96** (lose), second-half PF **1.90**.
- Decision / next: high-threshold band (0.75–0.78) looks better than 0.55, but **not stable enough to deploy**. Run **0.72** next + later validate on valid split / cooldown.

## 2026-09-07 — bt_minprob_072

- Hypothesis: if edge is wide, 0.72 should also PASS; if narrow/overfit, FAIL.
- Change: `--min-probability 0.72`.
- Result: **180 trades**, WR 40.6%, PF **0.986**, return **−1.5%**, DD **13.5%** → **GATE FAIL**. Band `[0.72,0.75)` alone: 125 trades, WR 36%, PnL **−$1500**; subset `≥0.75` still +$1347.
- Decision / next: sweet spot **sempit di ≥~0.75**. Jangan longgarin threshold. Next: validate policy 0.75 on **valid** split + cooldown anti re-entry — bukan grid threshold lagi.

## 2026-09-07 — stress batch (valid / cooldown / short)

- Hypothesis: if test PASS at 0.75 is real, valid 2024–2025 should also survive; cooldown/short filters may stabilize.
- Change: `--split valid`; `--cooldown-bars 16`; `--side short` (fade shorts only).
- Result:
  - **valid 0.75: FAIL** — 345 trades, PF 0.79, −33%, DD 44%.
  - test cd16: FAIL gate (PF 1.14, +4.3%) — softer than baseline.
  - valid cd16: FAIL — PF 0.89, −12.6%.
  - test short-only: PASS-ish (PF 1.27, +12%) ≈ baseline (longs were only 3 trades).
- Decision: **test PASS = mirage / regime**. Stop cherry-pick on test. Next methodology: choose threshold on **valid only**, freeze, one-shot test. If still fail → new target/policy, not more threshold on 2026.

## 2026-09-07 — grid_valid_070/075/078/080

- Hypothesis: pick min_prob on VALID only (no test peek), then freeze for one-shot test.
- Change: valid-only grid 0.70 / 0.75 / 0.78 / 0.80.
- Result: **all FAIL gate on valid**. Monotonic: higher threshold = less damage, but never profitable.
  - 0.70: PF 0.82, −66%, DD 69%
  - 0.75: PF 0.79, −33%, DD 44%
  - 0.78: PF 0.96, −2.6%, DD 11.5%
  - 0.80: PF 1.00, −0.04%, DD 6.4%, n=31 (least bad, still FAIL)
- Decision: **no honest one-shot test** — nothing to freeze that clears valid. Next = change R:R / target / confluence, not more fade+threshold on Model C.

## 2026-09-07 — valid080 R:R variants (tp2 / sl0.75_tp2 / tp25)

- Hypothesis: wider TP or tighter SL can salvage high-prob fades on valid.
- Change: min_prob 0.80 on valid; tp=2.0; sl=0.75+tp=2.0; tp=2.5.
- Result: **all worse or still FAIL**.
  - tp2: PF 0.73, −6.2% (WR drops ~29%, more SL)
  - sl0.75_tp2: PF 0.91, −2.3%
  - tp25: PF 0.84, −3.6%
  - Baseline valid 0.80 was least-bad (PF≈1.00 flat).
- Decision: **stop SL/TP/threshold knobs** on fade+Model C. Next research = directional / new label-policy stack, not more backtest grid.

## 2026-09-07 — dir_down (y_rev_down + short_any) valid grid

- Hypothesis: train on raw downside label; trade SHORT when P high — closer to PnL than fade-reversal proxy.
- Change: `--target y_rev_down --side short_any`; train once; valid min_p 0.55/0.65/0.70/0.75.
- Result: **catastrophic FAIL**. Best AUC **D≈0.603**; base rate ~**55%**; trades 6860→1632; WR stuck ~36%; PF 0.64→0.72; returns −100% → −93%.
- Decision: directional dump **rejected**. Do not one-shot test. Retrain fade Model C before any fade re-run. Next: either (a) scarce setup filter (confluence) + restore fade model, or (b) pause trading search and document “no edge under costs with current stack”.

## 2026-09-07 — phase B confluence (done)

- Hypothesis: scarcer setups (session + near fib) fix valid losses.
- Change: retrain fade Model C; valid with overlap/fib and london_ny/fib.
- Result: **all FAIL on valid**.
  - overlap+fib0.35: 167 trades, PF 0.69, −31%, DD 35%
  - overlap+fib0.25: 118 trades, PF 0.66, −26%, DD 31%
  - london_ny+fib0.35: 407 trades, PF 0.82, −36%, DD 37%
- Decision: **end trading-search this phase**. Pickier filters ≠ edge. No one-shot test. Current stack not deployable.

## 2026-09-07 — astro_ablation_E (INVALID for astrology)

- Hypothesis: first Model E with planets.
- Change: attempted `pysweph` install in env `xauusd` (Python **3.14**) → build failed (no wheel / needs MSVC). `enrich-astro` never wrote planet columns. Ablation still `astrology features missing`. Backtest was plain fade Model C on valid → FAIL (−97%) — not an astro result.
- Decision: use **skyfield** backend; re-run as `astro_ablation_E_v2` after `enrich-astro --force`.

## 2026-09-07 — astro_ablation_E_v2 (skyfield — REAL)

- Hypothesis: adding planetary features (Model E) improves ranking / trading vs A–D; shuffle should score worse than real.
- Change: `enrich-astro --force` (skyfield); research ablation + valid backtest; shuffle-test.
- Result: planets **present** (E=109 feats). Test AUC A0.639 B0.643 **C0.645** D0.642 **E0.643**. Best stays **C**. Shuffle E test AUC **0.645 ≥ real 0.643** → null **not beaten**. Backtest still Model C valid FAIL (−97%).
- Decision: **astrology family does not help this label/policy**. Do not deploy. Astro chapter closed unless new label/idea — not more E filters.

## 2026-09-07 — methodology harden (ChatGPT audit)

- Hypothesis: prior runs snooped test for model pick; WF eval_set leakage; label horizon spill.
- Change: valid-only model lock; purge train/valid by horizon; WF purge_bars + inner train holdout; richer WF stats; `docs/METHODOLOGY_AUDIT.md`.
- Result: code fixed going forward. Prior experiment numbers remain historical (not re-certified).
- Decision / next: re-run baseline A (+ optional C) under new rules before any new astrology claims.

## 2026-09-07 — post_harden_null_ranking (VALID EVIDENCE)

- Hypothesis: after first-hit lock + label grid H4h_ATR1 + valid-only selection, technical→astro ladder finds ranking edge.
- Change: harden (purge, valid-lock, next-open entry); label grid VALID; apply H4h_ATR1; ablation A–E; WF Model A 78 folds.
- Result: Valid AUC all ≈ **0.50** (A 0.506 best). B–E tidak naik. WF mean/median AUC **0.509/0.512**, P(>0.55)=3%, P(>0.60)=0%. Pre-harden “AUC 0.64 / min_prob PASS” = **INVALID FOR EVIDENCE**.
- Decision: **NULL EDGE** on first-hit ranking target. Jangan kejar fitur. Next = **barrier_v1** trade-outcome label + VALID policy grid (PF), TEST tetap sealed.

## 2026-09-07 — barrier_proof_v1 (VALID EVIDENCE)

- Hypothesis: triple-barrier `y_barrier_win` (fade SL1/TP1.5) + Model A–E + VALID policy grid (PF≥1.15, n≥40, DD≤25%) recovers tradeable edge.
- Change: `barrier-proof` — barrier labels (rate≈0.39), ablation on `y_barrier_win`, policy grid min_p×session on VALID; TEST locked.
- Result: Valid AUC all ≈ **0.50** (A 0.504 best). Accuracy ~0.60 **misleading** (base rate win≈38% → majority-class). Policy **eligible=0**. Least-bad `p0.55_any`: 420 trades, PF **0.975**, −6.3%, DD≈25%. `p0.70` PF 2.79 tapi **n=3** (noise, not eligible). Overlap filters worse.
- Decision: **NULL / NO DEPLOY** for barrier_v1 + fade + current features. Jangan buka TEST. Jangan kejar n=3. Stack ranking+barrier+policy di keluarga ini **habis bukti bersih**.

## 2026-09-07 — search continues (not stop)

- Stance: null closes **a path**, not the project. Next hunt = structural expectancy pockets on VALID (fade vs trend × session/ADX/vol/hour) **before** more ML.
- Tool: `python -m tpie expectancy-map` → candidates with mean_r_net>0 & n≥200 → focused model/policy only there.

## 2026-09-07 — expectancy_map_v1

- Hypothesis: some session/ADX/vol/hour pockets have positive fade|trend expectancy after costs (VALID).
- Result: **eligible=0** after spread 0.30. Gross (`mean_r`) positive in: trend/asia (+0.043), trend/low-ATR (+0.039), trend/london-open (+0.030), fade/london (+0.024). Net all negative; trend slightly less bad than fade overall (−0.10 vs −0.14 R).
- Decision: **edge dikikis biaya**, bukan “tidak ada struktur sama sekali”. Next = cost/RR sensitivity on those 4 pockets → cari kombinasi yang mean_r_net>0 di VALID.

## 2026-09-07 — pocket_sensitivity_v1

- Hypothesis: wider TP / tighter SL on gross-best VALID pockets can keep mean_r_net>0 under realistic spread.
- Result: **21 eligible** mostly at **spread=0**. At spread **0.10**, only **trend/asia** survives (SL1/TP2 mean_r_net≈+0.008; SL1/TP1.5 ≈+0.004; SL0.75/TP2 ≈0). At **spread 0.20–0.30: none**. Breakeven max spread for default RR: asia trend **0.10**, others **0.0**.
- Decision: **best candidate = trend + Asia session**, prefer **SL1 / TP2**. Edge real tapi **tipis vs cost**. Next: scarce filter inside Asia-trend (ADX/ATR/hour) aiming mean_r_net>0 at spread 0.30, VALID only — or treat 0.30 spread as too harsh and document cost ceiling.

## 2026-09-07 — asia_trend_filter_v1

- Hypothesis: scarce filters inside trend+Asia can keep mean_r_net>0 at spread **0.30** (VALID).
- Result: **7 eligible** @0.30. Best: `adx>=30 + atr_pctile>=0.5 + hours 3–6` (n=1444, WR≈36%, mean_r_net≈**+0.0057**, PF_r≈**1.008**). @0.10 best much stronger (low-ATR + h3–6, mean_r_net≈+0.073). Caveat: large filter search → multiple-testing risk.
- Decision: lock candidate **Asia trend SL1/TP2 + ADX≥30 + ATR%≥0.5 + hour 03–06 UTC**; stress with 2024 vs 2025 inside VALID before any TEST.

## 2026-09-07 — asia_dual_year_v1

- Hypothesis: some Asia-trend scarce filters have mean_r_net>0 at spread 0.30 in **both** 2024 and 2025.
- Result: scanned 288 · **eligible_dual_year=0** · gate FAIL. Least-bad worst-year: `adx>=20+atr>=0.65+h012+ap>=1.0` (~−0.011 both years, almost flat but still red). Prior “best” adx30+h3456 = pool+ but 2024 −0.17 / 2025 +0.14 → correctly rejected.
- Decision: **no stable deploy candidate at spread 0.30**. Next search options: (1) dual-year gate at spread **0.10** (cost ceiling), (2) change TF/hold, (3) different side/setup family — keep hunting, don’t freeze FAIL as the end.

## 2026-09-07 — asia_dual_year_s0p10

- Hypothesis: at spread **0.10**, some Asia-trend filters pass dual-year (2024∧2025) mean_r_net>0.
- Result: **PASS** — **84** eligible. Best by worst-year: `asia+trend+atr_pctile<=0.25+hours 3–6` · SL1/TP2 · n_pool=2168 · WR≈37% · mean_r_net 2024 **+0.063** / 2025 **+0.079** / pool **+0.070** · PF_r≈1.11. Simpler than ADX add-ons (same/near metrics).
- Decision: **lock candidate** (simplest): Asia + trend + low ATR% (≤0.25) + UTC 03–06 · spread ceiling **0.10**. Next: wire as explicit rule backtest on VALID (no ML), still **no TEST** until rule frozen + journaled; then one-shot TEST once.

## 2026-09-07 — locked_rule_bt_valid

- Hypothesis: frozen rule `asia_trend_lowatr_h0306` (spread 0.10, SL1/TP2, next-open) prints dual-year edge on VALID execution backtest.
- Result: n=636 · WR 35.8% · PF **1.05** · return **+23.3%** · maxDD **28.4%** → **GATE FAIL** (PF<1.15, DD>25). **2024** strong (PF 1.11, avgR +0.08, +$2807). **2025** weak (PF 0.98, avgR ≈0, −$475). Label dual-year + both years; execution path breaks 2025.
- Decision: **do not open TEST**. Edge direction real in 2024 / pool, not stable enough under execution. Next: tighten risk (cooldown / one-trade-per-session / DD control) or align barriers to next-open labeling — keep searching on VALID.

## 2026-09-07 — barrier_v2 implementation (smoke only)

- Hypothesis: misalignment close-barrier (v1) vs next-open backtest explains 2024/2025 gap.
- Change: `barrier_v2` — entry=`open[t+1]`, SL/TP from ATR[t] on entry, manage `t+2…t+1+H`, SL-first; docs `BARRIER_V2.md`; locked rule **unchanged**. No cooldown/TEST.
- Result: unit/smoke PASS (see `scripts/smoke_barrier_v2.py`).
- Decision: next = VALID re-baseline locked rule under V2 labels (user CMD); still no TEST/cooldown until V2 expectancy confirmed.

## 2026-09-07 — locked_rule_v2_rebaseline_valid

- Hypothesis: with barrier_v2 (next-open aligned), locked mask keeps dual-year positive expectancy.
- Result: **V2 label expectancy PASS dual-year** @ spread 0.10 — pool mean_r_net **+0.096** (PF_r≈1.15), 2024 **+0.087**, 2025 **+0.107** (n≈1188/984). Execution BT **unchanged** (PF 1.05, DD 28%, 2025 PF 0.98) — expected: same path; gap = **overlapping label samples (n=2172) vs one-position sequential trades (n=636)**.
- Decision: structural expectancy under V2 looks **stronger & more stable** than exec path. Next per plan: **cost/year robustness on V2** (spread grid), still no cooldown/TEST; then diagnose exec gap (clustering / one-position).

## 2026-09-07 — cost_grid_v2_locked_mask

- Hypothesis: locked mask V2 expectancy vs cost is a clean monotonic sensitivity (not noise).
- Result: **signal mean_r_net** 0.05→0.30: **+0.120 → +0.096 → +0.072 → +0.048 → +0.000** (monotonic ✅). Positive through **0.20**; pool ≈0 at 0.30 (2024 already −). **Exec** meanR/PF also monotonic; exec PF>1 up to **0.20** (barely), FAIL at 0.30; **2025 exec PF <1 for all spreads ≥0.10**. Long > short. Verdict script=`A_COST_ROBUST` for **signal curve**; monetization still **fragile** (one-pos + 2025).
- Decision: do **not** pick a spread / no cooldown yet. Next research Q remains execution gap (signal n=2172 vs trades≈640), not rule retune.

## 2026-09-08 — locked_rule_v2 path (selection) → TEST FAIL

- Hypothesis: Asia mask + `LATER_ANY` (occupancy_c1) fixes first-wins selection bias and holds OOS.
- Result: VALID soft proof PASS (PF≈1.24, DD≈15%, dual-year PF>1). **TEST one-shot FAIL** (`20260908_041451`): LATER PF **0.74**, meanR **−0.19**, eligible also negative; FIRST also ≤1. Config `locked_rule_v2.yaml` → `TEST_FAIL_DO_NOT_DEPLOY`.
- Decision: **do not retune** Asia/LATER from TEST. Path closed for deploy. Do not mine sibling filters of this mask using 2026.

## 2026-09-08 — TIME STRUCTURE DISCOVERY → NULL (month-end)

- Hypothesis (external / Gema-style): time S/R — month-end T0…T-5 elevates turning vs other days.
- Change: phenomenon-first (no strategy/PF). v1 saturated (±1ATR/16 ~95%). v2 stricter pre-reg turns; only `day_flip` looked like a candidate (bar-broadcast artifact risk). Year stability on **day-level** `day_flip`: **WEAK_UNSTABLE** (`20260908_085051`) — Δ>0 in **3/12** years, **0** years CI≠0+, pooled Δ≈0, holdout 2026 Δ negative.
- Decision: **CLOSE month-end / day_flip time-SR chapter** (null). No confluence on it. No calendar strategy. Pause TIME calendar claims unless a *new* pre-specified non-month-end hypothesis appears later.

## 2026-09-08 — ORB_ASIA_v1 → NULL (claim)

- Hypothesis: Asia open range (UTC h0) + probe h1–6 has distinct break/follow-through vs control h8→h9–14.
- Result (`20260908_085613`): P(break)≈99.6% both (saturated). Direction ~50/50. Mean FT ORB **lower** than CTRL (Δ≈−0.47 ATR, CI≠0) — opposite of classic ORB edge. Years Δp>0 = 1/9.
- Decision: **NULL for ORB-as-superior-breakout claim**. Do not hour-hunt. Minor FT finding not promoted to fade strategy.

## 2026-09-08 — Astro hypothesis framework reset

- Stance: Astrology = **hypothesis generator**, not ML kitchen-sink proof. Pipeline: CELESTIAL STRUCTURE → MARKET RESPONSE → (later) CONFLUENCE → execution last.
- Closed: Asia+LATER TEST FAIL; month-end/day_flip NULL; Asia ORB claim NULL.
- Next: lock one narrow celestial H1 before any new CMD (see `docs/ASTRO_HYPOTHESIS_FRAMEWORK_v2.md`).

## 2026-09-08 — LUNAR_PHASE_v1 syzygy → NULL

- Hypothesis (LOCKED): P(material turn) elevated on syzygy days (new/full ±30°) vs other; placebo φ+90°.
- Result (`20260908_090609`): Δ_syzygy≈**+0.029** CI includes 0 → **NULL**. Placebo Δ≈**+0.046** CI≠0 (stronger than syzygy). Years Δ>0 = 7/12; 2024 actually negative CI≠0.
- Decision: close this H1. Do not widen orb. Do not strategy. Next celestial H1 must be newly locked if continuing astro path.

## 2026-09-08 — MERCURY_RETRO_v1 → NULL

- Hypothesis (LOCKED): P(material turn) differs on Mercury-retrograde days vs direct; placebo flag +14d.
- Result (`20260908_090856`): Δ≈**+0.0016** CI **[−0.038, +0.042]** → **NULL**. p_retro≈p_direct≈0.57. Placebo also NS. Years 6/12.
- Decision: close H2. Do not strategy. Astro path continues only with a **new locked** H3 (or pause).

## 2026-09-08 — SUN_MARS_HARD_v1 → NULL

- Hypothesis (LOCKED): Sun–Mars hard aspect (0/90/180, orb 8°) elevates P(material turn); Sun–Jupiter = placebo.
- Result (`20260908_091100`): Δ_mars≈**+0.034** CI **[−0.008, +0.076]** → **NULL**. Jupiter placebo ≈0. Years same-sign 10/12 but pool NS; hold2026 Δ negative.
- Decision: close H3. Do not widen orb. Three celestial H1–H3 all NULL on this response metric — consider pause or switch hypothesis *class* (e.g. recurring cycle), not more random pairs.

## 2026-09-08 — LUNAR_CONTINUOUS_STATE_v1 (H4) → WEAK / not a clean CANDIDATE

- Hypothesis (LOCKED): continuous φ (8×45° bins) modulates vol / persist / vol-transition; placebo φ+90°.
- Result (`20260908_091839`): Script verdict `CANDIDATE` (family C only). **Re-read:** A vol NULL (KW p≈0.71). B persist χ² sig but **identical to placebo** (φ+90° = cyclic bin relabel → omnibus tests invariant) → not lunar-specific. C transition χ² **NS** (p≈0.21); only max−min range CI; placebo range smaller. Persist bin rates ≈0.48–0.51 (Δ≈2pp) — tiny.
- Decision: treat as **WEAK/UNSTABLE**, not strategy fuel. Fix future placebos (shuffle φ / block permute, not +90° with equal bins). No confluence. No bin trading.

## 2026-09-08 — LUNAR_HARMONIC_v1 (H5) → NULL — close lunar chapter

- Hypothesis (LOCKED): sin/cos(φ) informs vol/persist/transition beyond circular-shift nulls of φ.
- Result (`20260908_092440`): **NULL**, survivors=[]. A vol p≈0.92. C trans p≈0.19. B persist joint p≈1.2e-4 (also holdout tiny) but **emp_placebo_p≈0.335** — not rarer than random φ time-shifts. Amplitude tiny (R≈0.029 on logit).
- Decision: **close continuous lunar / lunar-harmonic path** with decent confidence under these response metrics. Do not strategy. Next ≠ more moon tweaks; new pre-specified hypothesis class if continuing.

## 2026-09-08 — LUNAR CHAPTER CLOSED

Hypotheses tested:
- Syzygy event (H1)
- Mercury retro event (H2)
- Sun–Mars hard aspect (H3)
- Lunar phase bins (H4)
- Lunar harmonic sin/cos + circular-shift placebo (H5)

Result: **No evidence of incremental information** for XAUUSD market-state responses under these definitions.

Interpretation: Celestial phase/event variables tested are not useful predictors here. H5 B-persist looked “sig” in-sample but failed circular-shift placebo (emp≈0.34) — likely temporal confound, not lunar.

Future work (if any): investigate **endogenous market time cycles** (pre-specified), not more external celestial tweaks. Do not reopen lunar/planet shopping.

## 2026-09-08 — TIME_CYCLE_v1 → NULL

- Hypothesis (LOCKED): pre-registered periods P∈{5,10,20,21,42,63,126,252} have excess spectral power in daily `vol_day` vs circular-shift null (Bonferroni 0.01/8).
- Result (`20260908_093117`): **NULL**, survivors=[]. Closest: P=21 emp_p≈**0.055** (fails raw 0.01). `|r|` secondary all weak. Holdout too short for long-P. Material-turn gaps mean≈2d (too dense for major-swing rhythm).
- Decision: no strategy; do not add periods post-hoc. Optional later: coarser turning-interval study (new lock).

## 2026-09-08 — NOTE (non-actionable)

- OBSERVED: TIME_CYCLE P=21 emp_p≈0.055 (closest). STATUS: failed Bonferroni / not actionable. Do not optimize.

## 2026-09-08 — H7 MAJOR_TURN_INTERVAL_v1 → NULL

- Hypothesis: intervals between major zigzag swings (2% daily) are non-random vs random event placement.
- Change: locked script `major_turn_interval_v1.py`; bins frozen; α=0.01.
- Result (`20260908_093455`): **NULL**. emp_p=**0.255**, hold_emp_p=0.475; n_swings=245; mean_gap≈17.9d, med=13d. Bins dominated by short gaps (1–7: 71, 8–14: 64); no long-cycle pile-up.
- Decision: do **not** retune zigzag % / bins. Chapter conclusion: simple external celestial + fixed endogenous cycle + simple major-turn interval — **no statistical edge** under locked defs. Pause; new work only with new pre-registered class.

## 2026-09-08 — TIME/CELESTIAL formal close + GOLD_EXPANSION_v1 LOCKED

- Change: `docs/TPIE_v1_LESSONS.md`; STATUS formal close; lock `docs/HYPOTHESIS_GOLD_EXPANSION_v1.md` + `scripts/gold_expansion_v1.py`.
- Claim: after ATR compression (pctile≤0.20, ≥2d, first-of-run), P(fwd 5d range ≥2·ATR) > random days (emp_p < 0.01).
- Decision: research only — no direction, no Challenge sizing until verdict. Run script when authorized.

## 2026-09-08 — GOLD_EXPANSION_v1 → NULL (saturated)

- Result (`20260908_094647`): **NULL** emp_p=**0.12**. n_entries=516. p_comp_k2≈**0.922** vs p_all≈**0.907** (Δ≈+1.5pp). null_mean≈0.907, null_p95≈0.926.
- Secondary: k1.5≈0.99, k3≈0.77 — still not a clean lift story for primary.
- Critical: 2024/2025/2026 baseline p_all_k2=**1.0** → almost every 5d window hits ≥2·ATR. Same class of failure as Asia ORB break saturation.
- Decision: claim fails under this lock. **Do not** sneak K/H retune. Optional next = **new** locked hyp with harder expansion (e.g. K=4 or H=1–2 / intraday MFE) if continuing Market State — else pause. No Challenge.

## 2026-09-08 — GOLD_TAIL_EVENT_v1 LOCKED (B — Tail Event Intelligence)

- Change: lock `docs/HYPOTHESIS_GOLD_TAIL_EVENT_v1.md` + `scripts/gold_tail_event_v1.py`.
- Claim: M15 vol compression (atr_pctile≤0.20 × 8 bars, first-of-run) raises P(fwd 16-bar range/atr in discovery top 5%) vs random timestamps; α=0.01.
- Not H8 retune (p95 anti-saturation). Session/range-comp descriptive only. No strategy / Challenge until verdict.

## 2026-09-08 — GOLD_TAIL_EVENT_v1 → CANDIDATE

- Result (`20260908_095323`): **CANDIDATE**. emp_p=**0.0** (null_mean≈0.050, null_p95≈0.057). n_entry=2330.
- Rates: p_comp_tail≈**9.6%** vs p_all≈**5.0%** (Δ≈+4.6pp). q95(R/atr)≈10.4.
- Stability: y2024 Δ≈+3.8pp, y2025 Δ≈+5.2pp (same sign). Holdout 2026: p_comp≈8.9% vs p_all≈4.7% (still lift; hold_emp_p≈0.02 descriptive).
- Caveats: secondary R≥3 still easy (comp≈95% / all≈71%) — p95 primary was the right anti-sat choice. Session table **not** for shopping (london 23% but n=64). Vol+range-comp overlap did **not** help (p≈5.4%).
- Decision: phenomenon survives null under lock. **No** strategy / direction / Challenge yet. Next only with new pre-locked direction or execution hyp if authorized.

## 2026-09-08 — GOLD_TAIL_DIRECTION_v1 LOCKED

- Change: `docs/HYPOTHESIS_GOLD_TAIL_DIRECTION_v1.md` + `scripts/gold_tail_direction_v1.py`.
- Claim: on compress+tail events, P(fwd close move aligns with `trend_bull_20_50`) > chance (shuffle-side null); α=0.01. Inherits H9 defs.
- Decision: research only — run when authorized; no Challenge.

## 2026-09-08 — GOLD_TAIL_DIRECTION_v1 → NULL

- Result (`20260908_095807`): **NULL**. emp_p=**0.015** (fails α=0.01). p_align≈**0.576** (n=224). null_mean=0.5.
- All compression (no tail filter): p_align≈**0.479** (n=2330) — no edge.
- Years: 2024 p≈0.38 (n=21), 2025 p≈0.57 (n=23) — unstable / thin. Holdout primary n=17, p≈0.53.
- Decision: **rate ≠ direction**. H9 CANDIDATE stands; this side proxy fails. No EMA swap. No Challenge. Next = pause, or **new** locked direction class (e.g. compression-range breakout) if authorized — not parameter shopping.

## 2026-09-08 — GOLD_TAIL_MECHANISM_v1 LOCKED (H11)

- Stance (GPT+Cursor): H9 = opportunity detection; do not jump to breakout bot; H11 = one mechanism family (prior-day range location → continuation side), not kitchen-sink.
- Change: `docs/HYPOTHESIS_GOLD_TAIL_MECHANISM_v1.md` + `scripts/gold_tail_mechanism_v1.py`.
- Claim: on compress+tail, P(align with loc≥0.5→long else short) > shuffle null; α=0.01. Session/tercile/MFE descriptive only.

## 2026-09-08 — GOLD_TAIL_MECHANISM_v1 → NULL

- Result (`20260908_100353`): **NULL**. emp_p=**0.01** (not strictly < 0.01). p_align≈**0.576** (n=224) — same ballpark as H10; not actionable.
- All-compress p_align≈0.489. Hold p≈0.47 (n=17). y2024≈0.48 / y2025≈0.65 (thin).
- Session/tercile tables: do **not** shop (london n=15). Terciles no clean directional story.
- Decision: location continuation fails like EMA. **Stop direction fishing.** Keep H9 as sole live candidate (rate). Next = pause formal, or pre-lock **non-directional** capture study (e.g. straddle/MFE timing) — not another side proxy.

## 2026-09-08 — GOLD_TAIL_CAPTURE_v1 LOCKED (H12)

- Stance: non-directional; inherit H9 compression/H; primary = mean(R_fwd) vs random timestamps; F=0.5 ATR cost + first-break ext descriptive only; no Challenge.
- Change: `docs/HYPOTHESIS_GOLD_TAIL_CAPTURE_v1.md` + `scripts/gold_tail_capture_v1.py`.

## 2026-09-08 — GOLD_TAIL_CAPTURE_v1 → CANDIDATE

- Result (`20260908_100846`): **CANDIDATE**. emp_p=**0.0**; hold_emp_p=**0.0**. n_entry=2330.
- mean R_fwd: compress **6.50** vs all **4.81** (Δ≈+1.69 ATR). median≈5.80. null_mean≈4.80, null_p95≈4.91.
- Years: 2024/2025 Δ≈+1.63 / +1.58 (same sign). Holdout mean 6.24 vs 4.69.
- Secondary: P(R≥5) 64% vs 36%; P(R≥8) 23% vs 12%; first-break mean ext 3.19 vs 2.21 (descriptive).
- Caveat: p_net_pos @ F=0.5 ≈ **1.0 / 0.995** — cost hurdle too low (saturated); **not** proof of tradable non-dir capture.
- Decision: H9+H12 = opportunity package. Still **no** strategy/Challenge. Next only pre-locked H13 execution with realistic costs — or pause.

## 2026-09-08 — GOLD_TAIL_CAPTURE_EXECUTION_v1 LOCKED (H13)

- Stance: monetization test only — first-break OCO, box SL, TP=2R, spread 0.10 + slips, one-position; null = random signal times; gate emp_p<0.01 & mean_r>0 & dual-year>0.
- Change: `docs/HYPOTHESIS_GOLD_TAIL_CAPTURE_EXECUTION_v1.md` + `scripts/gold_tail_capture_execution_v1.py`.
- No Challenge / live / lot sizing / retune after peek.

## 2026-09-08 — GOLD_TAIL_CAPTURE_EXECUTION_v1 → NULL

- Result (`20260908_101449`): **NULL**. emp_p=**0.73** (null_mean≈−0.017). Discovery: n=2255, mean_r≈**−0.030**, WR≈43%, PF≈**0.94**, sum_r≈−67, max_dd_r≈**−138**.
- Years (trade subset): 2024 mean_r≈+0.07, 2025≈+0.03 — but full discovery still negative (earlier years drag); gate fails on emp_p + overall mean_r.
- Holdout: mean_r≈+0.047, PF≈1.10, n=187; hold_emp_p=**0.3** — not better than random under same rule.
- Decision: **opportunity ≠ monetization**. H9/H12 remain CANDIDATE detectors only. Do not tweak H13. No Challenge. Formal pause on execution shopping unless new locked structure.

## 2026-09-08 — TPIE v1 FROZEN (final findings)

- Change: `docs/TPIE_v1_FINAL_FINDINGS.md`; STATUS chapter `FROZEN`.
- Stance (GPT+Cursor Option A): stop entry fishing; document detector vs monetization split; Challenge not proven.
- Surviving: H9+H12 opportunity detector. Dead: time/astro/cycles/direction/H13 execution.
- Next: only new pre-registered class or rest.

## 2026-09-09 — MRIE v1 START + REGIME_DISCOVERY_v1 LOCKED

- New chapter: Momentum Regime Intelligence Engine (`docs/MRIE_v1_CHARTER.md`) — day type radar, not candle prediction.
- Phase 1 lock: `docs/HYPOTHESIS_REGIME_DISCOVERY_v1.md` + `scripts/regime_discovery_v1.py`.
- Claim: frozen ex-post regimes; ex-ante LogReg beats label-shuffle null on 2025 valid (α=0.01).
- No entry/Challenge. TPIE remains frozen.

## 2026-09-09 — REGIME_DISCOVERY_v1 → NULL

- Result (`20260909_072449`): **NULL**. emp_p=**0.07**. acc_valid≈**0.268** < majority baseline≈**0.321** (always CHAOS). bacc≈0.343. hold_acc≈0.344.
- Null shuffle mean acc≈0.205 (real > typical null, but fails α=0.01 and majority gate).
- Label pathology: discovery **RANGE n=3** (~0.2%); valid primary has **no RANGE**. CHAOS/REVERSAL dominate (~27–34%).
- Decision: Phase 1 claim fails. Do not build trading plan on this classifier. Next = new locked regime taxonomy (e.g. RANGE via percentile, not atr<1.25) if continuing MRIE — not silent retune.

## 2026-09-09 — MRIE v2 LOCKED (intraday transition)

- SPV: do not retune v1; switch question to morning 3h → remainder regime (user DNA).
- Change: `docs/HYPOTHESIS_REGIME_INTRADAY_TRANSITION_v1.md`, `scripts/regime_intraday_transition_v1.py`, `docs/MRIE_AGENT_WORKLOG.md`.
- Clock: features 00:00–03:00 UTC; label 03:00–14:00 UTC; QUIET replaces broken daily RANGE; same LogReg/null gates.

## 2026-09-09 — REGIME_INTRADAY_TRANSITION_v1 → NULL

- Result (`20260909_073139`): **NULL**. emp_p=**0.17**. acc_valid≈**0.288** < maj CHAOS≈**0.321**. bacc≈0.387. hold_acc≈0.333.
- Null mean acc≈0.249 / p95≈0.304 — real not clearly extreme.
- Label pathology: **QUIET n=0** all slices (rng<1.5 almost never on gold remainder; rem_rng means ~7–10). CHAOS+REVERSAL dominate (~30% each).
- Confusion: model floods TREND_BULL/BEAR; true QUIET row empty.
- Decision: morning→remainder forecast under this taxonomy fails like v1. No entry plan. No threshold fishing. Await SPV for coarser state class or pause.

## 2026-09-09 — JANUARY_26_CASE_STUDY_v1 LOCKED

- SPV: no MRIE v3; case-study win window 26–28 Jan 2026 vs 100 random days (seed=42); 29 Jan contrast only.
- Change: `docs/HYPOTHESIS_JANUARY_26_CASE_STUDY_v1.md`, `scripts/january_26_case_study_v1.py`, worklog update.
- Observational portrait only — no strategy.

## 2026-09-09 — JANUARY_26_CASE_STUDY_v1 → PORTRAIT_FLAG (caveat)

- Result (`20260909_073652`): portrait=**PORTRAIT_FLAG**, n_ctrl=**81** (some random days missing bars/features).
- All-three HIGH_p80: `atr_pctile` (~p99), `close_loc_20` (~p93), `h4_trend_proxy` (+1 all), `h4_hhhl` — **DISCOUNT**: values all **0**; high pct-rank is sparse-binary artifact, not bullish HHHL structure.
- Win arc: 26 morning bullish/break PDH but day eff tiny; 27–28 strong signed/eff expansion; 29 signed negative, still high ATR%, H4 EMA still +, dist below PDH.
- Decision: document only — **high-vol + extended location + H4 trend-on** portrait. Not a trading rule. No n=3 curve-fit.

## 2026-09-09 — MOMENTUM_CONTROL_STATE_v1 LOCKED

- SPV: Environment vs Control (CONTINUE/DECAY/FLIP); H1; horizon +3; discovery quantiles only; no Jan tuning; no entry.
- Change: hyp + `scripts/momentum_control_state_v1.py` + worklog.

## 2026-09-09 — MOMENTUM_CONTROL_STATE_v1 → NULL

- Result (`20260909_074308`): **NULL**. P70_ATR≈0.717; ENV_ON disc≈21% (OK). Classes balanced (~35/38/27).
- Valid: acc≈**0.341** < maj DECAY≈**0.376**; pers≈0.326; emp_p=**0.31**; bacc≈0.343.
- P(CONTINUE\|predC)≈0.395; P(FLIP\|predF)≈**0.270** (worse than chance for FLIP).
- year_ok=False (most LOO years bacc < maj).
- Jan projection: **does not** show clean CONTINUE→CONTINUE→DECAY/FLIP; 27–28 often true CONTINUE but pred DECAY/FLIP; 29 often pred CONTINUE while true DECAY/FLIP.
- Decision: simple H1 control forecast fails. No MCS v2 fishing. No entry. Hard message per SPV.

## 2026-09-09 — TRADE_DECISION_FRAMEWORK_v1 pivot LOCKED

- SPV: stop prediction stack; build SOP H4→H1→M15 + mandatory SL; research arm SL_ON vs SL_OFF vs random.
- Change: `docs/TRADE_DECISION_FRAMEWORK_v1_SOP.md`, `docs/HYPOTHESIS_TDF_EXECUTION_v1.md`, `scripts/tdf_execution_v1.py`, worklog.

## 2026-09-09 — TDF_EXECUTION_v1 → NULL

- Result (`20260909_075116`): **NULL**. Claim failed gate (2)+(3).
- Valid SL_ON: n=1277 mean_r≈**0.290** maxDD≈−13.3 pf≈1.61; SL_OFF: n=1064 mean_r≈**0.418** (SL_OFF **beats** SL_ON on mean_r — opposite of claim).
- emp_p vs random SL_ON walker = **0.30** (not <0.01). 2024 SL_ON mean_r≈0.256 >0 (year alone OK).
- Jan proj (descriptive): 26 sum_r≈−5.05 (6 SL/time, wr0); 27≈+1.22; 28≈+7.30; 29≈−2.01 — rule does **not** protect day-26 chop or cleanly stop day-29; day-28 captures continuation.
- Decision: frozen H4/H1/M15+SL is not statistically special vs random; mandatory SL did not improve mean_r vs no-SL ablation in this encoding. Do **not** fish TDF v2 params. SOP remains human discipline doc; research claim closed NULL.

## 2026-09-09 — SPV close TDF claim; open JANUARY_TRADE_RECONSTRUCTION_v1

- SPV: SL = seatbelt not edge; edge likely discretionary + exit discipline; next = reconstruct Jan human decisions vs objective checklist — **not** TDF v2.
- Change: `docs/HYPOTHESIS_JANUARY_TRADE_RECONSTRUCTION_v1.md`, `scripts/january_trade_reconstruction_v1.py`.

## 2026-09-09 — JANUARY_TRADE_RECONSTRUCTION_v1 → RECONSTRUCTION_DONE (+ DIVERGENCE_HIGH)

- Result (`20260909_080607`): n_h1=92. LATE_DISC 26–28=**0.333**; ALIGNED_STOP 29=**0.435** (<0.50 → flag).
- Arc: 26 ALLOW≈57% LATE≈43% (choppy); 27–28 ALLOW↑ to **78%**, end_day_signed ≈9.5 → **19.8**; 29 still ALLOW≈**57%**, EARLY_STOP_GAP≈**57%**, H4 bull≈83%, day_signed end≈−2.0.
- Path sketch: first freeze **26 05:00 HOLD_MANAGE** (2×HOLD) → respect_end≈+2.75 ATR; ignore peak≈+26 / end≈+10.8. Naive freeze kills the win.
- Decision: checklist **does not** reliably mark day-29 STOP while H4 green; over-sensitive HOLD freeze ≠ day-29 lesson. Doc for human SOP only — no rule fishing / no expectancy claim.

## 2026-09-09 — SPV: TRADE MANAGEMENT ENGINE / POSITION_MANAGEMENT_v1 LOCKED

- SPV: stop indicator search; final layer = manage open risk (ADD/HOLD/PROTECT/EXIT); research A no-mgmt / B fixed TP / C trail / D risk-reduce.
- Change: `docs/TRADE_MANAGEMENT_ENGINE_v1_SOP.md`, `docs/HYPOTHESIS_POSITION_MANAGEMENT_v1.md`, `scripts/position_management_v1.py`.

## 2026-09-09 — POSITION_MANAGEMENT_v1 → NULL

- Result (`20260909_084054`): **NULL**. Gate wanted C/D > A; got **A best**.
- Valid 2025 mean_r: A **1.84** (n=127, p90≈8.93, ge5≈17%) · D 0.80 · C 0.66 · B **0.29** (p90≈1.99, ge5=0 — kills tails).
- 2024 same order: A 2.19 > D 0.59 > C 0.41 > B 0.10.
- Jan first turn-on ep: all arms **−1R SL** (not the 26–28 winner path — different start def).
- Decision: mechanical trail / early bank **worse** than hold-to-H4-flip on this encoding; fixed TP confirms trend-kill. Do **not** fish trail distance. Human PROTECT/EXIT remains process; no PM v2 param search.

## 2026-09-09 — TPIE_TRADING_PLAYBOOK_v1 OPS LOCK

- SPV: stop new pattern search; distill research into operational playbook (aggression, no-trade, $100 risk, scale, hold vs invalidation exit).
- Change: `docs/TPIE_TRADING_PLAYBOOK_v1.md`; TDF/management SOPs point here as live authority.

## 2026-09-09 — Playbook v1 SPV APPROVED (minor revision applied)

- Revisions: state **WAIT**; H4=thesis / H1·M15=early warning / SL=floor / H4 flip=last confirm; post-big-win → **PROTECT→WAIT**; Exness phases Survival→Cushion→Attack.
- Status: **FINAL OPERATIONAL** — no further fishing; behavior journal next.

## 2026-09-09 — XAUUSD Copilot v1 EXECUTE (Phase 0.5–1)

- SPV: Trading OS not BUY bot; TPIE hakim; no RSI/MACD until Phase 4; Daily Market Briefing = future killer.
- Delivered: `docs/XAUUSD_COPILOT_v1_ARCHITECTURE.md`, `src/xaucopilot/*`, schema SQLite, `scripts/copilot_validate_feed.py`, `scripts/copilot_collect.py`.
- Local agent host: MT5 IPC not found — validation report INVALID until user runs with open Exness MT5 (VPS/PC).

## Template next

```
## YYYY-MM-DD — <tag>
- Hypothesis:
- Change:
- Result:
- Decision / next:
```

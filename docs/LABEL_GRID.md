# Label grid protocol

## Goal
Choose **one** `(horizon, atr_multiple)` label config using **VALID only**.
Model **A (technical)** is the control — not the final feature family winner.

## Locked before results
See `config/label_grid.yaml`:

- Metric: `valid_auc`
- Constraints: labeled count, positive rate band, exclude fraction
- Tie-break: more VALID labeled samples if AUC within 0.005
- `use_test: false`

## Semantics
All cells use `first_hit_v1` (Option A): first threshold hit; neither/same-bar → exclude.

## After grid
1. Inspect winner in experiment artifacts.
2. Only if accepted: apply recommended label + `python -m tpie label`.
3. Then feature ladder B→D on VALID; open TEST once.

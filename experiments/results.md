# THR evaluation — measured results (10 pages, 70 elements; 6 PPTX / 4 PDF, generated + extracted)

## Table 1 — Order accuracy (Kendall tau / pairwise acc / norm. distance; mean [95% bootstrap CI])

| Method | Kendall tau ↑ | pairwise acc ↑ | norm. dist ↓ |
|---|---|---|---|
| Global y→x | 0.768 [0.665, 0.878] | 0.884 [0.833, 0.937] | 0.116 [0.063, 0.172] |
| Vanilla XY-Cut | 0.885 [0.758, 1.000] | 0.942 [0.882, 1.000] | 0.058 [0.000, 0.115] |
| THR | 0.981 [0.943, 1.000] | 0.990 [0.971, 1.000] | 0.010 [0.000, 0.029] |

Tier (Kendall tau): clean (7 pages) vs degenerate-overlap (3 pages)

| Method | clean τ | degenerate τ |
|---|---|---|
| Global y→x | 0.833 [0.718, 0.943] | 0.616 [0.467, 0.714] |
| Vanilla XY-Cut | 1.000 [1.000, 1.000] | 0.616 [0.467, 0.714] |
| THR | 0.973 [0.918, 1.000] | 1.000 [1.000, 1.000] |

## Table 2 — Ablation on PPTX pages (Kendall tau; component disabled via runtime monkeypatch)

| Configuration | Kendall tau ↑ |
|---|---|
| Full THR | 1.000 [1.000, 1.000] |
| − center-x column split | 0.716 [0.630, 0.838] |
| − horizontal divider | 1.000 [1.000, 1.000] |
| − invariant repair | 1.000 [1.000, 1.000] |
| − number–title merge | 1.000 [1.000, 1.000] |
| − container absorption | 1.000 [1.000, 1.000] |

## Table 3 — VLM reviewer guard

- Illegal (reversed-in-zone) VLM order blocked: **True** (diagnostic `pptx_vllm_order_zone_guarded`)
- Legal VLM order passed through: **True**
- Raw illegal VLM order τ = -1.0 → guarded output τ = 1.0
- Hallucinated texts (invented by THR): **0**

## Efficiency and intrinsic diagnostics

- Deterministic THR runtime: mean 1.235 ms/page, max 2.299 ms/page (best-of-7 per page).
- Repair/violation diagnostics over the 10-page benchmark: 0 (none).

## Per-page Kendall tau

| Page | Global y→x | XY-Cut | THR |
|---|---|---|---|
| three_cards (clean) | 0.6 | 1.0 | 1.0 |
| two_column (clean) | 0.714 | 1.0 | 1.0 |
| horizontal_zones (clean) | 1.0 | 1.0 | 1.0 |
| pdf_two_column (clean) | 0.714 | 1.0 | 0.81 |
| pdf_single_column (clean) | 1.0 | 1.0 | 1.0 |
| pdf_cover (clean) | 1.0 | 1.0 | 1.0 |
| pdf_two_col_figure (clean) | 0.8 | 1.0 | 1.0 |
| jagged_columns (degen) | 0.714 | 0.714 | 1.0 |
| jagged_three_cards (degen) | 0.467 | 0.467 | 1.0 |
| jagged_wide_two_col (degen) | 0.667 | 0.667 | 1.0 |

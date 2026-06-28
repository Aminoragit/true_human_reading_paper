# THR reading-order evaluation (reproducible)

`run_eval.py` generates the dummy documents in `dummy/` (6 PPTX via `python-pptx`, 4 PDF via
PyMuPDF), extracts their elements, runs THR (`normalize_reading_order`) plus two baselines
(Global `y->x`, Vanilla XY-Cut), and scores order accuracy against author-defined ground truth.

Run from this folder with a Python environment that has the project source on `PYTHONPATH`:

```
python run_eval.py
```

Outputs:
- `results.json` - machine-readable metrics
- `results.md` - the tables transcribed into Section 6 of the paper

Every number in the paper's Section 6 is produced here; none is hand-authored. Ground truth is known by
construction (each generated element carries its intended reading rank). Metrics: Kendall tau,
pairwise order accuracy, normalized Kendall distance, with page-level bootstrap 95% CIs (fixed
seed). Ablations disable one THR component at a time via runtime monkeypatch (no source edits).
The VLM-guard test injects an illegal in-zone reviewer order and checks it is blocked with zero
text hallucination.

Requires: `python-pptx`, `PyMuPDF` (`fitz`), and `numpy`.

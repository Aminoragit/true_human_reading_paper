# True Human Reading

Deterministic hierarchical zone decomposition for layout-aware document reading-order reconstruction.

This repository contains the paper, camera-ready figures, arXiv source package, and evaluation artifacts for **True Human Reading (THR)**. THR reconstructs human reading order in complex document layouts by combining layout structure, center lines, numbering, and borders with deterministic visual invariants.

## Paper

- [English Markdown manuscript](TRUE_HUMAN_READING_EN.md)
- [Korean Markdown manuscript](논문_TRUE_HUMAN_READING.md)
- [English PDF](arxiv/thr_en.pdf)
- [Korean PDF](arxiv/thr_kr.pdf)
- [arXiv source package, English](arxiv/thr_en_arxiv.zip)
- [arXiv source package, Korean](arxiv/thr_kr_arxiv.zip)

## Figures

The Markdown manuscripts use the PNG figures in [figures](figures). Figures 1-10 are rendered from the same TikZ diagrams used by the LaTeX paper. Figures 11-14 are measured evaluation visualizations rendered from the benchmark artifacts.

To regenerate the TikZ figures:

```bash
python experiments/render_tikz_figures.py
```

To regenerate the evaluation figures after running the benchmark:

```bash
python experiments/render_figures.py
```

## Evaluation Artifacts

- [Evaluation script](experiments/run_eval.py)
- [Measured results JSON](experiments/results.json)
- [Measured results table](experiments/results.md)
- [Dummy benchmark documents](experiments/dummy)

The benchmark covers 10 generated PPTX/PDF pages with known reading-order ground truth and compares THR against global `y->x` ordering and vanilla XY-Cut.

## arXiv Source

LaTeX sources are in [arxiv](arxiv). The English paper is compiled with pdfLaTeX:

```bash
cd arxiv
pdflatex thr_en
pdflatex thr_en
```

The Korean paper is compiled with XeLaTeX and Korean font support:

```bash
cd arxiv
xelatex thr_kr
xelatex thr_kr
```

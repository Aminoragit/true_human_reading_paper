"""Render the paper's TikZ diagrams to PNG files for the Markdown version."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import fitz

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ARXIV = ROOT / "arxiv"
FIGURES = ROOT / "figures"

FIGURE_MACROS = [
    ("fig02_problem_naive_vs_human.png", r"\figProblem"),
    ("fig01_system_pipeline.png", r"\figPipeline"),
    ("fig06_number_title_merge.png", r"\figNumberMerge"),
    ("fig07_container_border_priority.png", r"\figContainer"),
    ("fig03_three_level_hierarchy.png", r"\figHierarchy"),
    ("fig04_horizontal_divider.png", r"\figDivider"),
    ("fig05_column_center_gap.png", r"\figColumn"),
    ("fig08_xycut_decision.png", r"\figXycut"),
    ("fig09_invariant_repair.png", r"\figInvariant"),
    ("fig10_vllm_reviewer_guard.png", r"\figVllmGuard"),
]


def _tex_source() -> str:
    body = "\n\\clearpage\n".join(macro for _, macro in FIGURE_MACROS)
    return rf"""
\documentclass[11pt]{{article}}
\usepackage[margin=0.25in,paperwidth=8.5in,paperheight=4.8in]{{geometry}}
\usepackage{{graphicx}}
\usepackage{{pifont}}
\usepackage{{textcomp}}
\usepackage{{xcolor}}
\usepackage{{tikz}}
\usetikzlibrary{{positioning,arrows.meta,shapes.geometric,fit,backgrounds}}
\pagestyle{{empty}}
\newcommand{{\cmark}}{{\ding{{51}}}}
\newcommand{{\ra}}{{\ensuremath{{\rightarrow}}}}
\input{{fig_tikz_en}}
\begin{{document}}
{body}
\end{{document}}
""".strip()


def render() -> None:
    FIGURES.mkdir(exist_ok=True)
    pdflatex = shutil.which("pdflatex")
    if pdflatex is None:
        raise RuntimeError("pdflatex was not found on PATH")

    with tempfile.TemporaryDirectory(prefix="thr_tikz_") as tmp:
        build = Path(tmp)
        shutil.copy2(ARXIV / "fig_tikz_en.tex", build / "fig_tikz_en.tex")
        tex_path = build / "figures_for_markdown.tex"
        tex_path.write_text(_tex_source(), encoding="utf-8")

        for _ in range(2):
            subprocess.run(
                [pdflatex, "-interaction=nonstopmode", tex_path.name],
                cwd=build,
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )

        with fitz.open(build / "figures_for_markdown.pdf") as pdf:
            if len(pdf) < len(FIGURE_MACROS):
                raise RuntimeError(f"expected {len(FIGURE_MACROS)} rendered pages, got {len(pdf)}")

            matrix = fitz.Matrix(2.4, 2.4)
            for index, (name, _) in enumerate(FIGURE_MACROS):
                pix = pdf[index].get_pixmap(matrix=matrix, alpha=False)
                pix.save(FIGURES / name)


if __name__ == "__main__":
    render()
    print("rendered TikZ figures:", ", ".join(name for name, _ in FIGURE_MACROS))

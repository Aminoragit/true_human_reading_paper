"""THR reading-order evaluation on controlled dummy PPTX/PDF documents.

This harness:
  1. Generates real dummy .pptx (python-pptx) and .pdf (PyMuPDF/fitz) documents
     whose intended human reading order is known by construction (ground truth).
  2. Extracts page elements from the generated files.
  3. Runs the production THR reading-order logic (normalize_reading_order) plus two
     baselines (Global y->x, Vanilla XY-Cut) on the extracted elements.
  4. Computes order-accuracy metrics (Kendall tau, pairwise accuracy, normalized
     Kendall distance) against ground truth, with page-level bootstrap 95% CIs.
  5. Runs ablations (component disabled via runtime monkeypatch, no source edits).
  6. Runs the VLM-guard test (inject an illegal VLM order, verify it is guarded).

No experimental numbers are hand-authored; every value in results.json is measured.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Callable

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]  # .../vdr
SRC = ROOT / "src" / "search-engine"
sys.path.insert(0, str(SRC))

from workflow.preprocessing.layout_ocr.nodes import reading_order as ro  # noqa: E402

DUMMY = HERE / "dummy"
DUMMY.mkdir(parents=True, exist_ok=True)
RNG = np.random.default_rng(20240625)

EMU_PER_IN = 914400.0
PX_PER_IN = 96.0


# --------------------------------------------------------------------------------------
# Scenario specifications. Coordinates are in inches (pptx) or points (pdf).
# Each element: (id, text, x, y, w, h, gt_rank, kind). gt_rank = intended reading order.
# --------------------------------------------------------------------------------------
def _t(eid: str, text: str, x: float, y: float, w: float, h: float, gt: int, kind: str = "text") -> dict[str, Any]:
    return {"id": eid, "text": text, "x": x, "y": y, "w": w, "h": h, "gt": gt, "kind": kind}


# PPTX slide canvas: 13.333 x 7.5 inches (16:9).
def scen_three_cards() -> dict[str, Any]:
    els = [_t("title", "페이지 제목 표지", 0.6, 0.3, 12.1, 0.7, 1)]
    cols = [("L", "왼쪽", 0.8), ("M", "가운데", 4.9), ("R", "오른쪽", 9.0)]
    gt = 2
    for tag, name, x in cols:
        els.append(_t(f"{tag}_t", f"{name} 카드 제목", x, 1.5, 3.4, 0.6, gt)); gt += 1
        els.append(_t(f"{tag}_b1", f"{name} 본문 첫째 줄", x, 2.4, 3.4, 0.6, gt)); gt += 1
        els.append(_t(f"{tag}_b2", f"{name} 본문 둘째 줄", x, 3.3, 3.4, 0.6, gt)); gt += 1
    return {"name": "three_cards", "fmt": "pptx", "els": els}


def scen_two_column() -> dict[str, Any]:
    els = [_t("title", "두 단 레이아웃 제목", 0.6, 0.3, 12.1, 0.7, 1)]
    gt = 2
    for i in range(3):
        els.append(_t(f"L{i}", f"왼쪽 단 문단 {i+1}", 0.8, 1.6 + i * 1.4, 5.6, 1.1, gt)); gt += 1
    for i in range(3):
        els.append(_t(f"R{i}", f"오른쪽 단 문단 {i+1}", 7.0, 1.6 + i * 1.4, 5.6, 1.1, gt)); gt += 1
    return {"name": "two_column", "fmt": "pptx", "els": els}


def scen_vertical_divider() -> dict[str, Any]:
    els = [_t("title", "세로 분할자 제목", 0.6, 0.3, 12.1, 0.7, 1)]
    els.append(_t("divider", "", 6.62, 1.5, 0.06, 5.4, 0, "text"))  # thin tall line (gt 0 = ignore in GT)
    gt = 2
    for i in range(3):
        els.append(_t(f"L{i}", f"좌측 패널 줄 {i+1}", 0.9, 1.7 + i * 1.5, 5.3, 1.1, gt)); gt += 1
    for i in range(3):
        els.append(_t(f"R{i}", f"우측 패널 줄 {i+1}", 7.1, 1.7 + i * 1.5, 5.3, 1.1, gt)); gt += 1
    return {"name": "vertical_divider", "fmt": "pptx", "els": els}


def scen_horizontal_zones() -> dict[str, Any]:
    els = [_t("title", "상하 구역 제목", 0.6, 0.25, 12.1, 0.6, 1)]
    # upper zone: two cards
    els.append(_t("U_L", "상단 좌측 카드", 0.9, 1.2, 5.4, 1.6, 2))
    els.append(_t("U_R", "상단 우측 카드", 7.0, 1.2, 5.4, 1.6, 3))
    # wide whitespace gap ~ y 3.1..4.3, then lower zone full-width note + line
    els.append(_t("D_note", "하단 구역 안내 문장", 0.9, 4.5, 11.5, 0.9, 4))
    els.append(_t("D_body", "하단 구역 본문 줄", 0.9, 5.6, 11.5, 0.9, 5))
    return {"name": "horizontal_zones", "fmt": "pptx", "els": els}


def scen_numbered_row() -> dict[str, Any]:
    # five circled-number items, intentionally x-misordered within ~two rows; GT = numeric.
    els = [_t("title", "번호 우선 정렬 제목", 0.6, 0.3, 12.1, 0.7, 1)]
    # row 1 (y~1.8): place ② , ① , ③  out of x order
    els.append(_t("n2", "② 둘째 항목", 0.9, 1.8, 3.8, 0.8, 3))
    els.append(_t("n1", "① 첫째 항목", 5.0, 1.8, 3.8, 0.8, 2))
    els.append(_t("n3", "③ 셋째 항목", 9.1, 1.8, 3.8, 0.8, 4))
    # row 2 (y~3.2): ⑤ , ④ out of order
    els.append(_t("n5", "⑤ 다섯째 항목", 0.9, 3.2, 3.8, 0.8, 6))
    els.append(_t("n4", "④ 넷째 항목", 5.0, 3.2, 3.8, 0.8, 5))
    return {"name": "numbered_row", "fmt": "pptx", "els": els}


def scen_four_quadrant() -> dict[str, Any]:
    els = [_t("title", "사분면 카드 제목", 0.6, 0.25, 12.1, 0.6, 1)]
    quads = [("TL", "좌상", 0.9, 1.2, 2), ("TR", "우상", 7.0, 1.2, 3),
             ("BL", "좌하", 0.9, 4.3, 4), ("BR", "우하", 7.0, 4.3, 5)]
    for tag, name, x, y, gt in quads:
        els.append(_t(tag, f"{name} 사분면 카드 본문", x, y, 5.4, 2.4, gt))
    return {"name": "four_quadrant", "fmt": "pptx", "els": els}


# PDF canvas: 720 x 540 points (10 x 7.5 in). ASCII text (fitz default font).
def scen_pdf_two_column() -> dict[str, Any]:
    els = [_t("title", "Two Column Report Title", 40, 36, 640, 40, 1)]
    gt = 2
    for i in range(3):
        els.append(_t(f"L{i}", f"Left column paragraph number {i+1}", 44, 110 + i * 120, 300, 96, gt)); gt += 1
    for i in range(3):
        els.append(_t(f"R{i}", f"Right column paragraph number {i+1}", 376, 110 + i * 120, 300, 96, gt)); gt += 1
    return {"name": "pdf_two_column", "fmt": "pdf", "els": els}


def scen_pdf_single_column() -> dict[str, Any]:
    els = [_t("title", "Single Column Document Title", 40, 40, 640, 40, 1)]
    gt = 2
    for i in range(4):
        els.append(_t(f"P{i}", f"Body paragraph number {i+1} in single flow", 44, 110 + i * 95, 632, 80, gt)); gt += 1
    return {"name": "pdf_single_column", "fmt": "pdf", "els": els}


def scen_pdf_cover() -> dict[str, Any]:
    els = [_t("title", "Cover Page Main Title", 60, 70, 600, 50, 1),
           _t("subtitle", "Cover subtitle line below the title", 60, 150, 600, 36, 2)]
    gt = 3
    for i in range(3):
        els.append(_t(f"S{i}", f"Stacked section block number {i+1}", 60, 230 + i * 90, 600, 70, gt)); gt += 1
    return {"name": "pdf_cover", "fmt": "pdf", "els": els}


def scen_pdf_two_col_figure() -> dict[str, Any]:
    els = [_t("title", "Article With Figure Title", 40, 36, 640, 40, 1)]
    els.append(_t("L0", "Left column first paragraph text", 44, 110, 300, 110, 2))
    els.append(_t("L1", "Left column second paragraph text", 44, 240, 300, 110, 3))
    els.append(_t("Rimg", "Figure image placeholder region", 376, 110, 300, 150, 4, "image"))
    els.append(_t("R1", "Right column paragraph under figure", 376, 280, 300, 110, 5))
    return {"name": "pdf_two_col_figure", "fmt": "pdf", "els": els}


# Degenerate tier: column bboxes OVERLAP in x (connectors / inaccurate OCR boxes) so no
# clean vertical whitespace exists — the paper's explicit target where XY-Cut collapses.
def scen_jagged_columns() -> dict[str, Any]:
    els = [_t("title", "겹친 두 단", 0.6, 0.3, 12.1, 0.7, 1)]
    gt = 2
    for i in range(3):
        els.append(_t(f"L{i}", f"왼쪽 단락 {i+1}", 0.8, 1.5 + i * 1.25, 5.9, 1.0, gt)); gt += 1  # right edge ~6.7
    for i in range(3):
        els.append(_t(f"R{i}", f"오른쪽 단락 {i+1}", 6.3, 1.62 + i * 1.25, 5.9, 1.0, gt)); gt += 1  # left 6.3 < 6.7
    return {"name": "jagged_columns", "fmt": "pptx", "els": els}


def scen_jagged_three_cards() -> dict[str, Any]:
    els = [_t("title", "겹친 세 카드", 0.6, 0.3, 12.1, 0.7, 1)]
    gt = 2
    # three columns whose wide boxes overlap their neighbours in x (no clean gap)
    for tag, x, dy in (("L", 0.6, 0.0), ("M", 4.6, 0.10), ("R", 8.6, 0.0)):
        els.append(_t(f"{tag}_t", f"{tag} 카드 제목", x, 1.5 + dy, 4.2, 0.6, gt)); gt += 1
        els.append(_t(f"{tag}_b1", f"{tag} 본문 1", x, 2.3 + dy, 4.2, 0.6, gt)); gt += 1
        els.append(_t(f"{tag}_b2", f"{tag} 본문 2", x, 3.1 + dy, 4.2, 0.6, gt)); gt += 1
    return {"name": "jagged_three_cards", "fmt": "pptx", "els": els}


def scen_jagged_wide_two_col() -> dict[str, Any]:
    els = [_t("title", "겹친 넓은 두 단", 0.6, 0.3, 12.1, 0.7, 1)]
    gt = 2
    for i in range(4):
        els.append(_t(f"L{i}", f"좌측 항목 {i+1}", 0.8, 1.4 + i * 1.05, 6.2, 0.85, gt)); gt += 1  # right ~7.0
    for i in range(4):
        els.append(_t(f"R{i}", f"우측 항목 {i+1}", 6.5, 1.5 + i * 1.05, 6.0, 0.85, gt)); gt += 1  # left 6.5 < 7.0
    return {"name": "jagged_wide_two_col", "fmt": "pptx", "els": els}


# Well-formed, unambiguous benchmark (clean tier + degenerate-overlap tier).
BENCHMARK: list[Callable[[], dict[str, Any]]] = [
    scen_three_cards, scen_two_column, scen_horizontal_zones,
    scen_pdf_two_column, scen_pdf_single_column, scen_pdf_cover, scen_pdf_two_col_figure,
    scen_jagged_columns, scen_jagged_three_cards, scen_jagged_wide_two_col,
]
# Pages whose human reading order is genuinely ambiguous (column-major vs row-major both
# valid) — excluded from the accuracy benchmark per the well-formed assumption (paper §3).
AMBIGUOUS: list[Callable[[], dict[str, Any]]] = [scen_four_quadrant, scen_numbered_row]
SCENARIOS = BENCHMARK


# --------------------------------------------------------------------------------------
# Document generation + extraction (real files round-tripped).
# --------------------------------------------------------------------------------------
def build_pptx(spec: dict[str, Any]) -> dict[str, Any]:
    from pptx import Presentation
    from pptx.util import Emu, Inches

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    for el in spec["els"]:
        box = slide.shapes.add_textbox(Inches(el["x"]), Inches(el["y"]), Inches(el["w"]), Inches(el["h"]))
        box.text_frame.text = el["text"]
        box.name = el["id"]
    path = DUMMY / f"{spec['name']}.pptx"
    prs.save(str(path))

    prs2 = Presentation(str(path))
    slide2 = prs2.slides[0]
    pw = prs2.slide_width / EMU_PER_IN * PX_PER_IN
    ph = prs2.slide_height / EMU_PER_IN * PX_PER_IN
    text_items, image_items = [], []
    for shape in slide2.shapes:
        l = shape.left / EMU_PER_IN * PX_PER_IN
        t = shape.top / EMU_PER_IN * PX_PER_IN
        r = l + shape.width / EMU_PER_IN * PX_PER_IN
        b = t + shape.height / EMU_PER_IN * PX_PER_IN
        text = shape.text_frame.text if shape.has_text_frame else ""
        item = {"id": shape.name, "bbox": [l, t, r, b], "text": text}
        text_items.append(item)
    return {"source_type": "pptx", "width": pw, "height": ph,
            "text_items": text_items, "table_items": [], "image_items": image_items}


def build_pdf(spec: dict[str, Any]) -> dict[str, Any]:
    import fitz

    W, H = 720.0, 540.0
    doc = fitz.open()
    page = doc.new_page(width=W, height=H)
    id_by_text: dict[str, str] = {}
    for el in spec["els"]:
        rect = fitz.Rect(el["x"], el["y"], el["x"] + el["w"], el["y"] + el["h"])
        if el["kind"] == "image":
            page.draw_rect(rect, color=(0, 0, 0), fill=(0.85, 0.85, 0.85))
            page.insert_textbox(rect, el["text"], fontsize=11, fontname="helv")
        else:
            page.insert_textbox(rect, el["text"], fontsize=12, fontname="helv")
        id_by_text[el["text"].strip()] = el["id"]
    path = DUMMY / f"{spec['name']}.pdf"
    doc.save(str(path))

    doc2 = fitz.open(str(path))
    page2 = doc2[0]
    text_items, image_items = [], []
    used = set()
    for blk in page2.get_text("blocks"):
        x0, y0, x1, y1, btext = blk[0], blk[1], blk[2], blk[3], str(blk[4]).strip()
        if not btext:
            continue
        eid = id_by_text.get(btext)
        if eid is None:
            # tolerant match: prefix
            for txt, cand in id_by_text.items():
                if cand not in used and (btext.startswith(txt[:20]) or txt.startswith(btext[:20])):
                    eid = cand
                    break
        if eid is None or eid in used:
            continue
        used.add(eid)
        kind = next(e["kind"] for e in spec["els"] if e["id"] == eid)
        item = {"id": eid, "bbox": [x0, y0, x1, y1], "text": btext}
        if kind == "image":
            item["description"] = btext
            image_items.append(item)
        else:
            text_items.append(item)
    return {"source_type": "pdf", "width": W, "height": H,
            "text_items": text_items, "table_items": [], "image_items": image_items}


def build_page(spec: dict[str, Any]) -> dict[str, Any]:
    return build_pptx(spec) if spec["fmt"] == "pptx" else build_pdf(spec)


# --------------------------------------------------------------------------------------
# Methods: THR (production) + baselines.
# --------------------------------------------------------------------------------------
def run_thr(page: dict[str, Any]) -> list[str]:
    state = {"corrected_pages": {1: dict(page)}}
    out = ro.normalize_reading_order(state)
    blocks = out["ordered_pages"][1]["ordered_blocks"]
    ordered = sorted(blocks, key=lambda b: b.get("reading_order", 1e9))
    return [str(b.get("id")) for b in ordered]


def _elements(page: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for it in page.get("text_items", []) + page.get("image_items", []):
        l, t, r, b = it["bbox"]
        out.append({"id": it["id"], "l": l, "t": t, "r": r, "b": b,
                    "cx": (l + r) / 2, "cy": (t + b) / 2})
    return out


def run_global_yx(page: dict[str, Any]) -> list[str]:
    els = _elements(page)
    els.sort(key=lambda e: (round(e["t"], 1), e["l"]))
    return [e["id"] for e in els]


def run_xycut(page: dict[str, Any]) -> list[str]:
    els = _elements(page)
    W = float(page.get("width") or 1.0)
    H = float(page.get("height") or 1.0)

    def cut(group: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if len(group) <= 1:
            return group
        best = None  # (axis, pos, gapsize)
        for axis, lo, hi, span in (("y", "t", "b", H), ("x", "l", "r", W)):
            ivals = sorted((g[lo], g[hi]) for g in group)
            cur = ivals[0][1]
            for s, e in ivals[1:]:
                gap = s - cur
                if gap > 1.0 and (best is None or gap > best[2]):
                    best = (axis, (cur + s) / 2.0, gap)
                cur = max(cur, e)
        if best is None:
            return sorted(group, key=lambda g: (g["t"], g["l"]))
        axis, pos, _ = best
        key = "cy" if axis == "y" else "cx"
        a = [g for g in group if g[key] <= pos]
        b = [g for g in group if g[key] > pos]
        if not a or not b:
            return sorted(group, key=lambda g: (g["t"], g["l"]))
        return cut(a) + cut(b)

    return [g["id"] for g in cut(els)]


# --------------------------------------------------------------------------------------
# Metrics.
# --------------------------------------------------------------------------------------
def metrics(pred_ids: list[str], gt_rank: dict[str, int]) -> dict[str, float]:
    ids = [i for i in pred_ids if i in gt_rank]
    pred_rank = {i: k for k, i in enumerate(ids)}
    keys = list(gt_rank.keys())
    C = D = 0
    for a in range(len(keys)):
        for b in range(a + 1, len(keys)):
            i, j = keys[a], keys[b]
            if i not in pred_rank or j not in pred_rank:
                continue
            gs = gt_rank[i] - gt_rank[j]
            ps = pred_rank[i] - pred_rank[j]
            if gs * ps > 0:
                C += 1
            elif gs * ps < 0:
                D += 1
    tot = C + D
    if tot == 0:
        return {"tau": 1.0, "pairwise": 1.0, "dist": 0.0}
    tau = (C - D) / tot
    return {"tau": tau, "pairwise": C / tot, "dist": D / tot}


def bootstrap_ci(per_page: list[float], n: int = 2000) -> tuple[float, float]:
    arr = np.array(per_page, dtype=float)
    if len(arr) == 0:
        return (0.0, 0.0)
    means = [arr[RNG.integers(0, len(arr), len(arr))].mean() for _ in range(n)]
    return (float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5)))


def aggregate(rows: list[dict[str, float]], key: str) -> dict[str, float]:
    vals = [r[key] for r in rows]
    lo, hi = bootstrap_ci(vals)
    return {"mean": float(np.mean(vals)), "ci_lo": lo, "ci_hi": hi}


def _elapsed_ms(fn, arg) -> float:
    t0 = time.perf_counter()
    fn(arg)
    return (time.perf_counter() - t0) * 1000.0


# --------------------------------------------------------------------------------------
# Ablation via runtime monkeypatch (no source edits).
# --------------------------------------------------------------------------------------
def run_thr_ablated(page: dict[str, Any], disable: str) -> list[str]:
    saved: dict[str, Any] = {}

    def patch(name: str, fn: Any) -> None:
        saved[name] = getattr(ro, name)
        setattr(ro, name, fn)

    try:
        if disable == "divider":
            patch("_detect_horizontal_dividers", lambda entries, **k: ([], []))
        elif disable == "columns":
            patch("_pptx_detect_columns", lambda entries, **k: [ro._pptx_single_column(entries, reason="ablation")])
        elif disable == "repair":
            patch("_repair_pptx_backward_transitions", lambda blocks, **k: (blocks, []))
        elif disable == "number_merge":
            patch("_merge_pptx_number_title_blocks", lambda blocks: blocks)
        elif disable == "container":
            patch("_suppress_pptx_picture_overlaps", lambda blocks: blocks)
        return run_thr(page)
    finally:
        for name, fn in saved.items():
            setattr(ro, name, fn)


# --------------------------------------------------------------------------------------
# VLM guard test: inject an illegal VLM order and verify it is guarded.
# --------------------------------------------------------------------------------------
def run_guard_test() -> dict[str, Any]:
    # Four items sharing one deterministic reading zone (a single visual row, left->right).
    # The guard must reject a VLM order that reverses them (right->left = illegal) and keep text.
    zone = "root.zone:1.band:1.col:1.sec:1.row:1"
    base = []
    for i in range(4):
        x = 100.0 + i * 120.0
        base.append({
            "id": f"w{i}", "bbox": [x, 100.0, x + 90.0, 140.0],
            "left": x, "top": 100.0, "right": x + 90.0, "bottom": 140.0,
            "text": f"word {i}", "sort_text": f"word {i}", "_layout_ocr_kind": "text",
            "reading_zone_path": zone, "deterministic_reading_rank": i + 1,
        })
    gt = {f"w{i}": i + 1 for i in range(4)}
    n = len(base)

    def with_vllm(rank_fn) -> list[dict[str, Any]]:
        blocks = [dict(b) for b in base]
        for k, b in enumerate(blocks):
            b["reading_order_source"] = "pptx_specialist_vllm"
            b["reading_order"] = rank_fn(k, n)
        return blocks

    illegal = with_vllm(lambda k, n: n - k)   # w0->4 ... w3->1 (reversed = right-to-left)
    legal = with_vllm(lambda k, n: k + 1)     # w0->1 ... w3->4 (left-to-right)
    out_illegal, diag_illegal = ro._apply_vllm_order_inside_pptx_zones(illegal)
    _out_legal, diag_legal = ro._apply_vllm_order_inside_pptx_zones(legal)

    codes_illegal = [d.get("code") for d in diag_illegal]
    codes_legal = [d.get("code") for d in diag_legal]
    raw_illegal_ids = [str(b.get("id")) for b in sorted(illegal, key=lambda b: int(b.get("reading_order")))]
    guarded_ids = [str(b.get("id")) for b in out_illegal]
    in_texts = {b["text"] for b in base}
    out_texts = {str(b.get("text") or b.get("sort_text") or "") for b in out_illegal}
    halluc = len([t for t in out_texts if t and t not in in_texts])
    return {
        "guard_blocked_illegal": "pptx_vllm_order_zone_guarded" in codes_illegal,
        "guard_passed_legal": "pptx_vllm_order_zone_guarded" not in codes_legal,
        "hallucinated_texts": halluc,
        "tau_raw_illegal_vllm": round(metrics(raw_illegal_ids, gt)["tau"], 3),
        "tau_guarded_output": round(metrics(guarded_ids, gt)["tau"], 3),
    }


# --------------------------------------------------------------------------------------
# Main.
# --------------------------------------------------------------------------------------
CLEAN = {"three_cards", "two_column", "horizontal_zones", "pdf_two_column",
         "pdf_single_column", "pdf_cover", "pdf_two_col_figure"}


def _fmt(agg: dict[str, float]) -> str:
    return f"{agg['mean']:.3f} [{agg['ci_lo']:.3f}, {agg['ci_hi']:.3f}]"


def main() -> None:
    specs = [s() for s in BENCHMARK]
    pages = {sp["name"]: build_page(sp) for sp in specs}
    gts = {sp["name"]: {e["id"]: e["gt"] for e in sp["els"] if e["gt"] > 0} for sp in specs}
    methods = {"global_yx": run_global_yx, "xycut": run_xycut, "thr": run_thr}

    per_method: dict[str, list[dict[str, float]]] = {m: [] for m in methods}
    per_method_clean: dict[str, list[dict[str, float]]] = {m: [] for m in methods}
    per_method_deg: dict[str, list[dict[str, float]]] = {m: [] for m in methods}
    per_page: dict[str, dict[str, float]] = {}
    for sp in specs:
        name = sp["name"]
        per_page[name] = {}
        for m, fn in methods.items():
            mt = metrics(fn(pages[name]), gts[name])
            per_method[m].append(mt)
            (per_method_clean if name in CLEAN else per_method_deg)[m].append(mt)
            per_page[name][m] = round(mt["tau"], 3)

    table1 = {m: {k: aggregate(per_method[m], k) for k in ("tau", "pairwise", "dist")} for m in methods}
    tier = {
        "clean": {m: aggregate(per_method_clean[m], "tau") for m in methods},
        "degenerate": {m: aggregate(per_method_deg[m], "tau") for m in methods},
    }

    pptx_specs = [sp for sp in specs if sp["fmt"] == "pptx"]
    ablations = ["columns", "divider", "repair", "number_merge", "container"]
    table2 = {"full": aggregate([metrics(run_thr(pages[sp["name"]]), gts[sp["name"]]) for sp in pptx_specs], "tau")}
    for ab in ablations:
        table2[ab] = aggregate([metrics(run_thr_ablated(pages[sp["name"]], ab), gts[sp["name"]]) for sp in pptx_specs], "tau")

    # Efficiency (c) + intrinsic repair/violation diagnostics (b) over the benchmark.
    times_ms: list[float] = []
    diag_counts: dict[str, int] = {}
    for sp in specs:
        st = {"corrected_pages": {1: dict(pages[sp["name"]])}}
        times_ms.append(min(_elapsed_ms(ro.normalize_reading_order, st) for _ in range(7)))
        out = ro.normalize_reading_order(st)["ordered_pages"][1]
        for d in out.get("reading_order_diagnostics", []):
            code = str(d.get("code") or d.get("type") or "?")
            diag_counts[code] = diag_counts.get(code, 0) + 1
    efficiency = {
        "ms_per_page_mean": round(sum(times_ms) / len(times_ms), 3),
        "ms_per_page_max": round(max(times_ms), 3),
        "repair_violation_diagnostics_total": sum(diag_counts.values()),
        "diag_counts": diag_counts,
    }

    guard = run_guard_test()
    results = {
        "n_pages": len(specs), "n_pptx": len(pptx_specs), "n_pdf": len(specs) - len(pptx_specs),
        "n_clean": len(CLEAN), "n_degenerate": len(specs) - len(CLEAN),
        "n_elements": sum(len(gts[sp["name"]]) for sp in specs),
        "table1_accuracy": table1, "tier_tau": tier,
        "table2_ablation_tau": table2, "table3_guard": guard,
        "efficiency": efficiency, "per_page_tau": per_page,
    }
    (HERE / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    L = [f"# THR evaluation — measured results ({len(specs)} pages, {results['n_elements']} elements; "
         f"{len(pptx_specs)} PPTX / {results['n_pdf']} PDF, generated + extracted)\n",
         "## Table 1 — Order accuracy (Kendall tau / pairwise acc / norm. distance; mean [95% bootstrap CI])\n",
         "| Method | Kendall tau ↑ | pairwise acc ↑ | norm. dist ↓ |", "|---|---|---|---|"]
    names = {"global_yx": "Global y→x", "xycut": "Vanilla XY-Cut", "thr": "THR"}
    for m in methods:
        L.append(f"| {names[m]} | {_fmt(table1[m]['tau'])} | {_fmt(table1[m]['pairwise'])} | {_fmt(table1[m]['dist'])} |")
    L += ["", f"Tier (Kendall tau): clean ({len(CLEAN)} pages) vs degenerate-overlap ({results['n_degenerate']} pages)\n",
          "| Method | clean τ | degenerate τ |", "|---|---|---|"]
    for m in methods:
        L.append(f"| {names[m]} | {_fmt(tier['clean'][m])} | {_fmt(tier['degenerate'][m])} |")
    L += ["", "## Table 2 — Ablation on PPTX pages (Kendall tau; component disabled via runtime monkeypatch)\n",
          "| Configuration | Kendall tau ↑ |", "|---|---|", f"| Full THR | {_fmt(table2['full'])} |"]
    ab_names = {"columns": "− center-x column split", "divider": "− horizontal divider",
                "repair": "− invariant repair", "number_merge": "− number–title merge",
                "container": "− container absorption"}
    for ab in ablations:
        L.append(f"| {ab_names[ab]} | {_fmt(table2[ab])} |")
    L += ["", "## Table 3 — VLM reviewer guard\n",
          f"- Illegal (reversed-in-zone) VLM order blocked: **{guard['guard_blocked_illegal']}** "
          f"(diagnostic `pptx_vllm_order_zone_guarded`)",
          f"- Legal VLM order passed through: **{guard['guard_passed_legal']}**",
          f"- Raw illegal VLM order τ = {guard['tau_raw_illegal_vllm']} → guarded output τ = {guard['tau_guarded_output']}",
          f"- Hallucinated texts (invented by THR): **{guard['hallucinated_texts']}**",
          "", "## Efficiency and intrinsic diagnostics\n",
          f"- Deterministic THR runtime: mean {efficiency['ms_per_page_mean']} ms/page, "
          f"max {efficiency['ms_per_page_max']} ms/page (best-of-7 per page).",
          f"- Repair/violation diagnostics over the {len(specs)}-page benchmark: "
          f"{efficiency['repair_violation_diagnostics_total']} ({efficiency['diag_counts'] or 'none'}).",
          "", "## Per-page Kendall tau\n", "| Page | Global y→x | XY-Cut | THR |", "|---|---|---|---|"]
    for sp in specs:
        n = sp["name"]
        tag = "clean" if n in CLEAN else "degen"
        L.append(f"| {n} ({tag}) | {per_page[n]['global_yx']} | {per_page[n]['xycut']} | {per_page[n]['thr']} |")
    (HERE / "results.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("results written to results.json and results.md")
    print(json.dumps({"table1": {m: round(table1[m]["tau"]["mean"], 3) for m in methods},
                      "tier": {t: {m: round(tier[t][m]["mean"], 3) for m in methods} for t in tier},
                      "guard": guard}, indent=2))


if __name__ == "__main__":
    main()

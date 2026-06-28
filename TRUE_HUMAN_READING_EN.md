# True Human Reading: Deterministic Hierarchical Zone Decomposition for Layout-Aware Document Reading-Order Reconstruction with Layout Structure, Center Lines, Numbering, and Borders

**THR (True Human Reading)**

*Author information is anonymized for double-blind review.*

---

## Abstract

Even when OCR and layout detection extract every element (text, table, figure) on a page in a document-understanding pipeline, the problem of **serializing those elements in the order a human actually reads them** remains an unsolved bottleneck. A naive `y→x` raster scan or a global left-to-right ordering breaks the order across semantic units on real-world slides and documents that mix multi-column layouts, card panels, process diagrams, center dividers, numbering, and borders/containers. This paper proposes **THR**, a deterministic algorithm that takes as input the set of page elements produced by an OCR engine (OLMOCR2) and a layout detector (a layout-parser–style layout server), and reconstructs the left-to-right, top-to-bottom human reading order by jointly considering composite visual cues such as **layout structure, center lines, numbering, and borders**. THR performs a four-stage hierarchical zonal decomposition that (1) splits the page into major zones by horizontal dividers, (2) separates full-width bands/headers within each zone, (3) divides bands into columns based on center lines, vertical separators, and panel edges, and (4) orders only the sections/leaves inside each column left-to-right and top-to-bottom with XY-Cut++. The ordering result must pass the visual invariants "no right-to-left within the same band," "no bottom-to-top across bands," and "zone completion before moving on"; on violation, THR repairs it by bubble-swap while emitting diagnostics. THR further restricts the vision-language model (VLM) to an **auxiliary reviewer strictly inside deterministic leaf zones** rather than a text generator, structurally precluding order collapse from hallucination. On a controlled synthetic benchmark (10 dummy PPTX/PDF pages), THR surpasses both a global raster scan and a pure XY-Cut (Kendall τ 0.98 vs. 0.77 and 0.89, respectively), and on degenerate layouts where overlapping bounding boxes preclude any clean cut it far exceeds both baselines (τ 0.62) at τ 1.00. We present the design principles and complexity together with this measured evaluation and the system's built-in self-verification diagnostics.

**Keywords:** reading-order reconstruction, document layout analysis, XY-Cut, hierarchical zoning, human reading order, OCR post-processing, vision-language-model guard

---

## 1. Introduction

### 1.1 Background and Importance

Most existing open-source and commercial document parsers are designed primarily for English documents in PDF form, on the assumption that a document faithfully follows an ideal, single-flow layout convention. In real-world practice, however, the documents created and shared most frequently are not PDFs but **PPTX and DOCX** files, and these are often authored in an **infographic style** to aid sharing and presentation comprehension. A single page of such a document rarely follows a simple left-to-right, top-to-bottom linear flow; instead, even within one page it is partitioned into multiple semantic regions laid out simultaneously. As a result, conventional parsers can extract the text and content itself yet frequently scramble its order, and this **data corruption introduced at the serialization stage** propagates directly into downstream LLMs, inducing hallucination and other quality degradations.

Downstream tasks such as retrieval-augmented generation (RAG), document question answering, and knowledge-graph construction all consume "the result of serializing a document into a text sequence." Here, **extracting elements correctly** and **connecting elements in the correct order** are two different problems. The former belongs to OCR and layout detection, which have advanced greatly, but the latter—**reading-order reconstruction**—still relies on heuristics and fails systematically on complex pages.

In particular, for documents whose **semantic units are spatially partitioned**—slides (PPTX), report covers, infographics—the approach of simply flowing elements top-to-bottom and left-to-right is fatal. When a human reads such a page, they unconsciously (i) divide the whole into large regions, (ii) finish reading one region before moving to the next, and (iii) use visual cues such as center dividers, borders, numbering, and arrows as evidence for boundaries and order. Existing serialization does not model this cognitive process.

![Figure 1](figures/fig02_problem_naive_vs_human.png)

**Figure 1.** Problem definition. For the same composite slide, (left) the wrong order produced by a global `y→x` raster scan—reading the three card titles horizontally first and then jumping back to the bodies, breaking the meaning—versus (right) the human reading order reconstructed by THR—reading the left card fully, then the middle, then the right.

### 1.2 Why It Is Hard

Reading-order reconstruction is hard for the following reasons.

- **Multi-level structure.** A page has a recursive structure: bands (horizontal strips) contain columns (vertical), columns contain sections, and sections contain leaf elements. No single-level rule explains the whole.
- **Imperfect bboxes.** The bounding boxes produced by OCR/layout detection overlap inaccurately or are misaligned because of arrows, connectors, and rotated text. A clean cut line does not always exist.
- **Ambiguity of visual cues.** An arrow indicates a "transition direction between zones," not a command to flatten every element into one row. A center line may be a column boundary or mere decoration. Numbering is a sort key but can conflict with position.
- **VLM hallucination.** If the entire ordering is delegated to a vision-language model, it fabricates non-existent elements or returns visually impossible orders (jumping back up from bottom to top).

### 1.3 Limitations of Existing Methods

Prior work on reading-order reconstruction falls into four families that, while complementary, share common limitations on composite layouts.

First, the **projection-based geometric approach**, the XY-Cut family [1, 2], recursively cuts a page along empty whitespace (recursive projection cut) to produce a deterministic, interpretable order. This approach, however, presupposes clean cut lines, so the cut fails on slides where arrows, connectors, and inaccurate bounding boxes cross semantic regions. It also does not treat **semantic visual cues** such as center lines, numbering, and borders as first-class citizens—thus failing to reflect the human's region-by-region reading—and it neither detects nor repairs backward visual transitions in the result.

Second, **learning-based layout and reading-order models** [3, 4] predict order with sequence labeling or transformers and perform strongly on aligned training data. Yet they generalize poorly to out-of-distribution layouts such as slides and infographics, and their low determinism and reproducibility make them hard to adopt as a trusted basis in production.

Third, the **layout-detection/OCR preprocessing** family [5, 6, 8] accurately produces "what is where" but does not resolve "in what order to read." Extraction and ordering are thus distinct problems, and improvements in detection do not guarantee ordering quality.

Fourth, **end-to-end VLM page understanding** [7] can interpret a page's meaning and describe a reading strategy, but carries the risks of hallucination, non-determinism, and references to non-existent elements. Consequently, using a VLM as the single decider of global order may return visually impossible orders, making it difficult to serve as the single source of truth in production serialization.

In short, existing work satisfies only some of *determinism, generalization, visual-cue exploitation, and hallucination control*; none reconstructs the human reading order of composite layouts while meeting all four requirements simultaneously.

### 1.4 Our Approach and Contributions

We reconstruct reading order not by learning but by **deterministic structural rules**, modeling human reading cognition as a four-stage hierarchical zoning, and demoting the VLM to an auxiliary reviewer inside verified leaf zones. Our specific contributions are:

1. **A four-stage hierarchical zoning algorithm, THR, that integrates layout structure, center lines, numbering, and borders.** THR decomposes a page in the order major zone → band/header → column → section/leaf, and at each stage uses a different visual cue (horizontal divider, full-width header, center gap/vertical separator, numbering/container) as boundary evidence.
2. **A formalization of visual reading invariants and their automatic repair and diagnostics.** It checks "no right-to-left within the same band," "no bottom-to-top across bands," and "zone completion before moving on," repairs violations by bubble-swap, and exposes zone re-entry and note-annotation-placement violations as diagnostic codes.
3. **A guard design that restricts the VLM to a reviewer.** The VLM's order is applied only inside deterministic zone partitions, and is discarded—reverting to deterministic ordering—if it violates zone boundaries. The source text always preserves the deterministic source (OOXML/layout/OLMOCR/table markdown).
4. **A unified dispatch of per-format human reading strategies.** Within one framework, PPTX is routed to hierarchical zoning (§4.3), DOCX/DOCS to OOXML order preservation, XLSX/XLS/CSV to table-first region order, and others (PDF/image) to region XY-Cut++.
5. **A measured evaluation on a controlled synthetic benchmark (§6).** On dummy PPTX/PDF documents, THR surpasses both global ordering and pure XY-Cut (Kendall τ 0.98 vs. 0.77/0.89), with the gain concentrated on degenerate overlapping-bbox layouts (THR τ 1.00 vs. baselines 0.62). The evaluation script and artifacts are released for reproduction.

---

## 2. Related Work

This section is not a list of papers but a **map of differences**, organized into four families.

**(A) Projection-based geometric reading order — the XY-Cut family.** Classical XY-Cut recursively cuts a page horizontally/vertically along empty whitespace to produce block reading order. This family is deterministic, interpretable, and learning-free, but presupposes clean cut lines and thus collapses on slides where arrows, connectors, and inaccurate bboxes cross boundaries. THR **demotes XY-Cut to a leaf-stage ordering tool**, places a semantic zoning stage on top of it, and pairs clean splits with relaxed center splits to explicitly absorb cases where the cut line crosses some bboxes.

**(B) Learning-based layout and reading-order models.** Approaches that predict reading order with sequence labeling/graphs/transformers are strong on aligned training data but generalize poorly to out-of-distribution layouts (slides, infographics) and are weak in reproducibility and determinism. THR differs in that it operates without training data and makes it **verifiable** that the output satisfies visual invariants.

**(C) Layout detection/OCR preprocessing (layout-parser, OCR engines).** layout-parser–style detectors and OCR engines (including OLMOCR2) produce "what is where." This work is a post-processing layer that **consumes** their output, separating extraction from ordering. We leverage the large Picture/Region container bboxes returned by detectors as **strong boundaries (borders)**, but keep the text itself on a deterministic source.

**(D) Vision-language-model (VLM) page understanding.** A VLM can look at a page screenshot and describe a human reading strategy, but carries the risks of hallucination, non-determinism, and references to non-existent elements. This work uses the VLM not as the **decider of global order** but as a **reviewer inside deterministic zones**, gating VLM results by element-ID matching, duplicate checks, and spatial invariants.

| Family | Strength | Limitation | THR's difference |
|---|---|---|---|
| (A) XY-Cut | Deterministic, learning-free | Assumes clean whitespace, ignores visual cues | Demoted to leaf stage + semantic zoning + relaxed split |
| (B) Learning-based | Strong on aligned data | Weak OOD, non-deterministic | Learning-free, verifiable invariants |
| (C) Detection/OCR | Produces "what/where" | Order unresolved | Consume container as border, reconstruct order separately |
| (D) End-to-end VLM | Semantic understanding | Hallucination/non-determinism | Restricted to reviewer + guard |

Representative techniques per family are (A) recursive X-Y projection cut and its variants [1, 2], (B) layout pre-training and sequence-based reading-order prediction [3, 4], (C) layout-detection and document-parsing toolkits and benchmarks [5, 6], and (D) OCR-free and OCR-based vision-language document understanding [7, 8]. This section focuses on a family-level positioning rather than enumerating individual techniques, emphasizing how THR addresses the limitations of each family.

---

## 3. Problem Formulation

A page $P$ is given as a set of elements $B = \{b_1, \dots, b_n\}$. Each element $b_i$ has a type $\tau_i \in \{\text{text}, \text{table}, \text{image}\}$, a bounding box $\mathrm{bbox}(b_i) = (\ell_i, t_i, r_i, \beta_i)$ (left, top, right, bottom), a text payload $x_i$, and a source $s_i$ (OOXML/layout/OLMOCR/table markdown). The page width and height are $W, H$.

The goal is to find a permutation $\pi$ such that the serialization $(b_{\pi(1)}, \dots, b_{\pi(n)})$ matches the **human reading order**. We assume—**only for well-formed documents**, i.e., pages whose semantic regions are identifiable from visual cues such as dividers, headers, columns, numbering, and borders—that the correct order satisfies two classes of constraints. Pages where this assumption is weak (collage-style free layouts) are treated as a limitation in §7.

- **Local monotonicity.** Within the same visual row (band), left-to-right; within the same visual column, top-to-bottom.
- **Zone completion.** Once a higher-level region is entered, move to another higher-level region only after reading all of its sub-regions/elements.

Formally, the transition of two adjacent elements $(b_{\pi(k)}, b_{\pi(k+1)})$ is **illegal** in the following cases (the tolerance values $\epsilon_x, \epsilon_y$ are given in Appendix A).

- *Right-to-left violation:* the two elements are in the same band and $\mathrm{cx}(b_{\pi(k+1)}) + \epsilon_x < \mathrm{cx}(b_{\pi(k)})$.
- *Bottom-to-top violation:* the two elements are in different bands and $t_{\pi(k+1)} + \epsilon_y < t_{\pi(k)}$.
- *Same-column backtrack:* the two elements are in the same column (horizontal overlap > 20%) and $\mathrm{cy}(b_{\pi(k+1)}) + \epsilon_y < \mathrm{cy}(b_{\pi(k)})$.

Here $\mathrm{cx}, \mathrm{cy}$ are center coordinates and $\epsilon_x, \epsilon_y$ are tolerances proportional to element size. THR's output aims to drive the number of these illegal transitions to zero.

---

## 4. Method

### 4.1 Overall Structure and Per-Format Dispatch

THR's entry point is a normalization routine invoked per page (code: `normalize_reading_order`). Each page is routed to a different human-reading strategy according to its source type.

![Figure 2](figures/fig01_system_pipeline.png)

**Figure 2.** Overall pipeline. Input document → page render → (OLMOCR2 OCR + layout-parser–style layout detection) → element normalization → **THR reading-order reconstruction** → ordered blocks / page markdown output. THR internally consists of four steps: format dispatch → hierarchical zoning → invariant repair → diagnostics.

| Source type | Strategy name | Core rule |
|---|---|---|
| DOCX/DOCS | `document-ooxml-human-order` | Preserve the precomputed OOXML/text order (by reading_order_hint, top, left) |
| XLSX/XLS/CSV | `spreadsheet-human-region-order` | Table first, then same-band right-side regions left-to-right, then the rest top-to-bottom |
| PPTX | `pptx-three-level-human-reading` | Four-stage hierarchical zoning (the core of this section) + VLM guard + backward-transition repair |
| Others (PDF/image) | `layout_ocr-region-xy-cut` | Region-level XY-Cut++ + late-source tail-block repair |

This dispatch deliberately rejects the temptation to "order every page by one rule." Formats with trustworthy native structure (word/spreadsheet) preserve that order, and only free-layout formats (slides/PDF) apply geometric/semantic reconstruction.

### 4.2 Element Collection and Normalization: First-Class Handling of Numbering and Borders

Before hierarchical zoning, THR performs three preprocessing steps on PPTX pages. This is the stage that elevates the visual cues of **numbering** and **borders** to first-class signals for order reconstruction.

**(1) Number–title merge.** It detects standalone sequence numbers—circled `①②③④⑤⑥⑦⑧⑨` or a single digit inside a small box (roughly ≤ 46×42 px)—and combines them with the nearest title text in the same visual band (or the title whose box contains the number's center). The merged result becomes a form like `"② Title text"` and takes the union of the two bboxes as its new boundary. This prevents the problem of "number" and "title" scattering into different elements and splitting the order.

**(2) Inline fragment anchoring.** Small image fragments such as "part of text"/glyph fragments, or small numeric/bullet text fragments of four characters or fewer, are aligned (sort_bbox) to the bbox of a sufficiently large text/table anchor so they attach to the body flow.

**(3) Picture overlap suppression.** Non-text, small-area blocks overlapping a large figure (border/container) are absorbed into the figure. However, meaningful text or explicit tables (tables from layout/ooxml/pptx sources) are not absorbed. The text of absorbed fragments is preserved as the figure's supplemental text. The figure bbox is expanded slightly (about 0.6%) in proportion to page size to robustly capture near-boundary elements.

![Figure 3](figures/fig06_number_title_merge.png)

**Figure 3.** Numbering handling. (left) Input where the circled number `②` and the title are separated. (center) Number–title merge produces a single block `② …`. (right) In-row ordering uses position (x) as the primary key and the **number value as a secondary key**, breaking ties among items that share the same x and whose order is otherwise ambiguous, to guarantee the logical order `①②③`.

![Figure 4](figures/fig07_container_border_priority.png)

**Figure 4.** Border/container priority. A large Picture/Region container (border) is treated as a strong boundary, and non-text fragments inside it as well as near-boundary fragments are absorbed into the container. Meaningful text and explicit tables are excluded from absorption.

### 4.3 PPTX Hierarchical Zoning

> **Terminology (number of stages).** The 'three-level' in the implementation strategy name `pptx-three-level-human-reading` refers to the three nested *zone levels* **major zone · column · section**. The processing *pipeline*, on the other hand, consists of **four processing stages**: (1) major-zone split → (2) band/header separation → (3) column split → (4) section/leaf ordering. The two expressions denote different aspects of the same algorithm (nesting depth vs. processing order); hereafter this paper describes it as "four-stage" by processing order.

The core PPTX strategy recursively decomposes the page into the following hierarchy.

```
major zone (horizontal divider / full page)
  └─ band / header (full-width header separation)
       └─ column (center gap / vertical separator / panel edge)
            └─ section (header inside the column)
                 └─ leaf block (LTR-TTB XY-Cut++)
```

![Figure 5](figures/fig03_three_level_hierarchy.png)

**Figure 5.** Four-stage hierarchical zone tree. How a page is recursively decomposed into major zone → band → column → section → leaf, with an example of the `reading_zone_path` assigned to each node (e.g., `root.zone:1.band:2.col:1.sec:1`).

#### 4.3.1 Stage 1 — major zone: horizontal divider detection (center line/divider)

The evidence for splitting a page into the largest semantic regions is the **horizontal divider**. THR scores three kinds of divider candidates.

- **Full-width whitespace band.** If the horizontal gap unoccupied by elements is large enough (height ≥ max(8, 0.012·H)) and the horizontal coverage of elements crossing its center line is below 20%, it is a divider candidate. Confidence is proportional to the gap size and (0.20 − coverage).
- **Visible horizontal rule.** An element with width ratio ≥ 0.68 and a very small height (≤ max(3, 0.010·H))—i.e., an actually drawn horizontal line. Confidence 0.92.
- **Full-width header/banner.** A strip with width ratio ≥ 0.76 and a medium height (≤ max(44, 0.12·H)). Confidence 0.83+.

The whitespace-band candidate confidence formalizes the code heuristic as the following monotone function:

$$c_{\text{ws}} \;=\; \min\!\Big(0.96,\; 0.70 + \min\big(0.18,\; 5\,g/H\big) + 0.35\,(0.20 - \kappa)\Big),$$

where $g$ is the gap height, $H$ the page height, and $\kappa \in [0, 0.20)$ the horizontal coverage of elements crossing the gap's center line. Thus confidence increases monotonically as the **gap widens** ($g\uparrow$) and **fewer elements cross** ($\kappa\downarrow$), saturating at 0.96. This formula quantifies the design principle that "a zone boundary is more certain the wider and emptier it is."

Candidates are merged by proximity, and only those with confidence ≥ 0.70 are accepted. A divider is valid only outside the top/bottom 2.5% margins (y ratio 0.025–0.975). Elements are assigned to zones by center-y along the accepted divider boundaries, and a multi-column row mistakenly split by a divider (left/right column center signatures match) is re-merged. If no reliable divider exists, the whole page becomes a single major zone and proceeds to the next stage (fallback).

![Figure 6](figures/fig04_horizontal_divider.png)

**Figure 6.** Horizontal divider detection. Three candidate types (whitespace band / visible rule / full-width banner) with their confidences, and the upper/middle/lower major zones they form. Also shown is the re-merge when a multi-column row is mistakenly split by a divider.

#### 4.3.2 Stage 2 — band/header: full-width header first

Within each major zone, **side labels** (left-side vertical NoteCheck/reference labels) and **note/instruction annotations** are separated first. Next, text occupying at least 62% of the zone width and sufficiently thin is detached as a **band header (title)**, and the rest becomes the body. The body is again split into multiple **bands** along full-width headers. Annotations (note / `*reference` / `caution` / instruction boundaries of the form `1)`…`9)`) are forced to come after the body, structurally preventing the violation of "an annotation being read before the body."

#### 4.3.3 Stage 3 — column: center line, vertical separator, panel edge

The band body is divided into columns. THR tries two column signals in sequence.

1. **Center gap cluster.** Sort the **center x** of narrow elements (less than 68% of zone width) and, where the gap between adjacent centers exceeds a threshold (max(24, 0.065·W), or max(36, 0.11·segment_width) in PPTX detail), cut a column boundary there. This is the part that uses the "center line" as a first-class basis for column splitting.
2. **Panel edge gap.** Scanning elements by left alignment, start a new column when the previous column's right boundary + gap (max(16, 0.03·W)) is exceeded.

Of the two methods, the one satisfying the usability condition "2–4 columns, of which at least 2 columns have ≥ 2 elements" is adopted. If both fail, the center-x gaps of narrow elements are re-analyzed to attempt vertical-separator/center-gap-based groups; if still unstable, a single column is used. Columns are always sorted left-to-right by their left x.

![Figure 7](figures/fig05_column_center_gap.png)

**Figure 7.** Column splitting. (top) How a large gap in the histogram of element center-x becomes the center line / column boundary. (bottom) The left/middle/right three columns formed by vertical separators (thin, tall line/divider) and panel edges, and the left→middle→right reading.

#### 4.3.4 Stage 4 — section/leaf: XY-Cut++ left-to-right, top-to-bottom

Inside each column, **sections** (thin text occupying ≥ 62% of column width, or a numbered instruction header) are again taken as headers to partition regions, and the final leaf elements are sorted left-to-right and top-to-bottom by XY-Cut++ (§4.4). Each element is assigned a `reading_zone_path` (e.g., `root.zone:1.band:2.col:1.sec:1`), a `reading_zone_role` (zone_title/section_header/body/note_annotation), and a deterministic rank.

### 4.4 XY-Cut++ Recursive Splitting: clean vs relaxed

Leaf ordering and the region ordering of generic (PDF/image) pages are handled by a common recursive function. A segment (group of elements) selects a split candidate in the following priority.

1. **Spanning block split.** Split top/bottom around a thin full-width anchor (header/banner) occupying at least 68% of segment width. The anchor itself becomes its own group.
2. **Clean split.** A horizontal/vertical cut whose cut line **crosses no bbox**. Ranked by gap and balance.
3. **Relaxed center split.** When no clean cut exists, cut by center coordinates while allowing the cut line to cross some bboxes (at most 20% of the total). A crossing element is assigned to the side it overlaps more. This is a device for slides where arrows, connectors, and inaccurate bboxes intrude on the boundary.
4. **clean vs relaxed selection.** If the clean gap is too small (a tiny inter-row gap) and relaxed produces a much larger page split (gap ratio ≥ 5×, improved balance), choose relaxed. Otherwise choose clean.
5. On split failure, column/row fallback (`_sort_columns_or_rows` → `_row_sort_entries`).

Recursion terminates at segment size ≤ 2 or depth ≥ 8, and leaves are ordered by row clustering.

![Figure 8](figures/fig08_xycut_decision.png)

**Figure 8.** XY-Cut++ split decision flow. spanning → clean(x,y) → relaxed(x,y) → clean/relaxed arbitration → fallback. Includes an example of how a relaxed split separates two columns crossed by an arrow.

### 4.5 Row Clustering and Number-First Ordering

The basic unit of leaf ordering is the **visual row**. Scanning elements top-to-bottom, an element joins the same row if its center-y is within the row tolerance (max(4, 0.6·min_height)). A height-ratio guard (1.8×) prevents a very tall element from wrongly absorbing a small one. Within a row, elements are sorted left-to-right (x), with the **sequence number as a secondary key**: the sort key is `(x, number value)`, so the number breaks ties among `①②③` items that share the same x position (the same column) and whose order is therefore not determined by position alone.

### 4.6 Visual Reading Invariants and Repair

After ordering, THR checks whether the result satisfies the §3 invariants and repairs violations. Repair occurs at two levels.

- **Zone-level repair.** If a zone is re-entered (returning to a zone already left) or contains an illegal transition, that zone is re-flattened by row ordering and marked with the `pptx_visual_monotonicity` repair tag.
- **Strict-axis monotonicity repair.** If two adjacent elements are in the same row (axis overlap ≥ 0.90) but right-to-left, or in the same column but bottom-to-top, the two are swapped (bubble-swap). It stabilizes over multiple passes.

![Figure 9](figures/fig09_invariant_repair.png)

**Figure 9.** Invariants and repair. (left) Examples of right-to-left / bottom-to-top violations and zone re-entry. (right) The monotone order after bubble-swap repair, and the diagnostic codes emitted (`pptx_backward_transition_repaired`, `pptx_strict_axis_monotonicity_repaired`, `pptx_reading_zone_reentered`).

The repair process leaves **diagnostics** as a by-product (see the diagnostics catalog in Appendix B). These become **self-verification signals** that quantify output quality without ground-truth labels (§6).

### 4.7 The Guard That Restricts the VLM to a Reviewer

When the VLM provides a PPTX order hint (`pptx_specialist_vllm`), THR applies it **only inside deterministic zone boundaries**. Within a group bound by the same `reading_zone_path`, the VLM order is taken as a candidate ordering, but if that candidate contains an illegal transition it is discarded and reverted to row ordering. When discarded, the `pptx_vllm_order_zone_guarded` diagnostic is emitted. The core principles are:

- The VLM **does not generate** text. The source text always preserves the deterministic source (OOXML/layout/OLMOCR/table markdown).
- The element IDs the VLM references must be matched against the current page's IDs.
- If the VLM order creates right-to-left / bottom-to-top, it is not allowed even with semantic labels or arrows.

![Figure 10](figures/fig10_vllm_reviewer_guard.png)

**Figure 10.** VLM guard. Inside the deterministic zone partition (fixed), the VLM proposes a leaf order, and if the proposal violates zone boundaries or monotonicity, the gate blocks it and reverts to deterministic ordering.

### 4.8 Output Contract

Each page produces ordered `ordered_blocks`, type-wise `text_items`/`table_items`/`image_items`, and reading-order metadata (`reading_order`, `reading_order_confidence`, `reading_order_source`, `reading_order_strategy`, `reading_order_tree`, `reading_order_diagnostics`). **The page markdown takes the chunk order as the single source of truth** and concatenates in that same order. Figures carry not the image itself but the VLM image-analysis text wrapped in `[PICTURE]…[/PICTURE]` tags in the body, and tables are carried as markdown tables.

---

## 5. Complexity Analysis

Let $n$ be the number of elements per page.

- **Row clustering** `_row_sort_entries` compares each element with existing rows, so it is $O(n^2)$ in the worst case but effectively $O(n\rho)$ for a row count $\rho \ll n$.
- **Clean/relaxed split search** sorts within a segment and then linearly scans split points, so $O(n \log n)$. Recursion depth is bounded by 8, giving an overall $O(n \log^2 n)$ level.
- **Divider/column/section detection** is sort + linear scan, $O(n \log n)$.
- **Invariant repair**'s strict-axis bubble-swap is $O(n^2)$ passes in the worst case, but terminates early in proportion to the number of violations.

Thus, on typical slides (tens to hundreds of elements), THR runs in **milliseconds** with no training/inference cost. The VLM is optional, and since its output is used only for in-zone auxiliary ordering, it does not dominate overall determinism or latency.

---

## 6. Evaluation

> **How we evaluate.** This section evaluates THR on a **controlled synthetic benchmark** (§6.2). All numbers are measured and reported with page-level bootstrap 95% confidence intervals (fixed seed). The reproduction scripts and artifacts—dummy-document generation, element extraction, ordering, and scoring—are in the repository's `experiments/` (`run_eval.py`, `results.json`).

### 6.1 Research Questions (RQ)

- **RQ1.** Does THR get closer to the human ground-truth order than existing serializations (global `y→x`, pure XY-Cut) on complex layouts?
- **RQ2.** Does each component of the four-stage zoning (horizontal divider, column split, number merge, container absorption, invariant repair) actually contribute to quality?
- **RQ3.** How much does the VLM reviewer guard block hallucination/backward transitions?
- **RQ4.** Under what conditions does THR fail?

### 6.2 Datasets and Ground Truth

Evaluation is performed on a **controlled synthetic benchmark**. Using `python-pptx` and `PyMuPDF`, we programmatically generate dummy **6 PPTX + 4 PDF documents (10 pages, 70 elements)** and assign each element its intended reading order at generation time, which constitutes the **ground truth**. Elements (bbox·text) are then re-extracted from the generated files and fed to THR, so the full extract-and-order path actually runs. The pages fall into two splits.

- **Clean split (7 pages).** Multi-column card, two-column, upper/lower-zone, cover, and single-flow pages whose semantic regions are visually well separated.
- **Degenerate split (3 pages).** Pages where column bounding boxes **overlap in x** so that no clean vertical whitespace exists—emulating connectors and inaccurate OCR boxes, the case this paper targets.

Pages whose human reading order is genuinely ambiguous (e.g., row-major vs. column-major in a 2×2 grid) are excluded from the benchmark per the well-formed assumption of §3 and discussed separately in §7. The synthetic benchmark has the advantage of unambiguous ground truth but is limited in scale and diversity; scaling to a large annotated corpus of real documents is future work.

![Figure 11](figures/exp_documents.png)

**Figure 11.** The 10 dummy documents used for evaluation (elements re-extracted after generation). The top five and bottom-left two are the clean split with well-separated regions; the bottom-right three (`jagged_*`) are the degenerate split whose column bounding boxes **overlap in x**.

### 6.3 Baselines

1. **Global `y→x`**: order all elements simply top-to-bottom, left-to-right (the weakest baseline).
2. **Vanilla XY-Cut**: clean split only, no semantic zoning/repair.
3. **THR (proposed)**: the deterministic full pipeline. Since no VLM hint is supplied in the accuracy comparison, THR and THR−VLM are identical here; the VLM guard is evaluated separately in Table 4 of §6.5.

### 6.4 Metrics

**(a) Order accuracy vs. ground truth.**

- *Kendall τ* / *Spearman ρ*: correlation between the predicted and ground-truth permutations.
- *Normalized rank edit distance*: based on the number of adjacent swaps.
- *Pairwise order accuracy*: the fraction of pairs with $b_i \prec b_j$ in the ground truth that the prediction preserves.

**(b) Intrinsic diagnostic metrics (no ground truth needed, built into the system).** Use the occurrence rate of THR's diagnostic codes as a quality proxy.

| Diagnostic code | Meaning | Lower is better |
|---|---|---|
| `pptx_backward_transition_repaired` | Backward-transition repair occurred in a zone | ✓ |
| `pptx_strict_axis_monotonicity_repaired` | Same row/column strict backtrack repaired | ✓ |
| `pptx_reading_zone_reentered` | Zone re-entry (completion violation) | ✓ |
| `pptx_note_annotation_not_last` | Annotation before body | ✓ |
| `pptx_reading_zone_transition_violation` | Residual backward transition in a zone | ✓ |
| `pptx_vllm_order_zone_guarded` | VLM order blocked by the guard | (guard activation rate) |

> **Limitation of the diagnostic proxy (beware circularity).** Once repair (§4.6) removes violations, the residual violations of the *final* output converge to zero. Hence the diagnostic occurrence rate is a proxy not for *final accuracy* but for **input difficulty and repair-intervention frequency**. (b) does not replace the ground-truth metrics of (a); one must report the **pre-repair violation rate** and the **post-repair residual violation rate** separately. A high pre-repair rate that drops to zero post-repair should be read as "the input was hard but the algorithm reconstructed it well," yet this alone does not guarantee agreement with the human ground truth.

**(c) Efficiency.** Processing time per page; latency with vs. without VLM calls.

### 6.5 Results

All numbers are **measured** on the §6.2 benchmark; brackets are page-level bootstrap 95% confidence intervals (fixed seed).

**Table 1. Order accuracy (RQ1).** THR surpasses both baselines.

| Method | Kendall τ ↑ | pairwise acc ↑ | norm. distance ↓ |
|---|---|---|---|
| Global `y→x` | 0.768 [0.665, 0.878] | 0.884 [0.833, 0.937] | 0.116 [0.063, 0.172] |
| Vanilla XY-Cut | 0.885 [0.758, 1.000] | 0.942 [0.882, 1.000] | 0.058 [0.000, 0.115] |
| **THR (proposed)** | **0.981 [0.943, 1.000]** | **0.990 [0.971, 1.000]** | **0.010 [0.000, 0.029]** |

THR's advantage is concentrated in the **degenerate (overlapping-bbox) split** (Table 2). On the clean split both XY-Cut and THR are near-perfect, but on the degenerate split—where no clean vertical whitespace exists—XY-Cut collapses to row-major (τ 0.62) while only THR recovers the column structure (τ 1.00).

**Table 2. Kendall τ by difficulty split.**

| Method | clean (7p) τ | degenerate-overlap (3p) τ |
|---|---|---|
| Global `y→x` | 0.833 [0.718, 0.943] | 0.616 [0.467, 0.714] |
| Vanilla XY-Cut | 1.000 [1.000, 1.000] | 0.616 [0.467, 0.714] |
| **THR (proposed)** | 0.973 [0.918, 1.000] | **1.000 [1.000, 1.000]** |

![Figure 12](figures/exp_jagged_columns.png)

**Figure 12.** Reading order on a degenerate (overlapping-column) page. Numbered badges are each method's reading position; arrows trace the path. Global `y→x` and Vanilla XY-Cut (left, center) collapse to a left-right row-major zigzag because no clean vertical whitespace exists (τ 0.71, red), whereas THR (right) uses center-line column splitting to read the left column fully before moving to the right (τ 1.00, green).

![Figure 13](figures/exp_three_cards.png)

**Figure 13.** Reading order on a clean multi-column (three-card) page. Global `y→x` (left) reads the three card titles horizontally first, breaking the meaning (τ 0.60), while XY-Cut and THR (center, right) finish each card in turn (τ 1.00). On cleanly separated structure both methods are accurate.

**Table 3. Ablation (RQ2).** Kendall τ on the 6 PPTX pages with one component disabled at a time (runtime monkeypatch).

| Configuration | Kendall τ ↑ |
|---|---|
| Full THR | 1.000 [1.000, 1.000] |
| − center-line column split | 0.716 [0.630, 0.838] |
| − horizontal divider detection | 1.000 [1.000, 1.000] |
| − invariant repair | 1.000 [1.000, 1.000] |
| − number–title merge | 1.000 [1.000, 1.000] |
| − container absorption | 1.000 [1.000, 1.000] |

The single component that drives *order accuracy* on this benchmark is **center-line column splitting** (removing it drops 1.00→0.72). Removing the divider, repair, number merge, or container absorption leaves accuracy unchanged on this page set, meaning these pages do not stress those functions up to the accuracy threshold (the components act on other layouts and on diagnostics).

**Table 4. VLM reviewer guard (RQ3).** A reviewer proposes a reversed (right-to-left, illegal) order for four elements sharing one zone.

| Item | Result |
|---|---|
| Illegal proposal blocked (`pptx_vllm_order_zone_guarded`) | blocked |
| Legal proposal passed through | passed |
| τ before guard (raw proposal) → after guard | −1.00 → 1.00 |
| Texts generated/altered by THR | 0 |

The guard discards the illegal VLM order and reverts to deterministic ordering, recovering accuracy from −1.00 to 1.00, and never generates or alters a single character of text (zero hallucination by design).

**Efficiency and diagnostics.** Deterministic THR runs in **1.2 ms/page** on average (max 2.3 ms; best of 7 runs per page), operating in milliseconds with no training/inference cost (§5). Across the full 10-page benchmark, no backward-transition/repair diagnostics (`pptx_backward_transition_repaired`, etc.; §6.4(b)) were emitted at all—i.e., the deterministic ordering already satisfied the invariants and repair never needed to intervene, consistent with the "− invariant repair = 1.00" row of Table 3. Diagnostics are an auxiliary signal that activates only on harder inputs.

### 6.6 Qualitative Analysis and Failure Cases (RQ4)

The per-page Kendall τ (repository `experiments/results.md`) shows THR reaching τ=1.00 on the clean split's multi-column card, two-column, upper/lower-zone, cover, and single-flow pages, and τ=1.00 on all three overlapping-column pages of the degenerate split, ahead of both baselines (0.47–0.71). The only shortfall is a clean two-column page on the generic (PDF) path (τ=0.81), where region XY-Cut++ over-splits the two columns into upper/lower bands instead of reading each column fully (§7). Pages that are ambiguous even to humans (2×2 grids whose correct order splits between row-major and column-major) are excluded from the benchmark per the §3 assumption.

---

## 7. Discussion

**When it works well.** THR is strong on structural pages where visual cues (dividers, headers, center gaps, numbering, borders) exist to some degree. Being deterministic, it guarantees the same output for the same input and lets quality be tracked via diagnostics.

**When it breaks.** (i) Free-layout collages with almost no visual cues, (ii) cases where bboxes are so inaccurate that row/column clustering collapses, (iii) pages whose order is ambiguous even to humans. In these cases THR conservatively converges to the row-ordering fallback, which is a safe failure that "fails wrongly but predictably." We also observed that the generic (PDF/image) region XY-Cut++ path over-splits a clean two-column PDF into upper/lower bands, failing to read a column to completion (measured Kendall τ 0.81); extending the center-line column split used on the PPTX path to the generic path would mitigate this.

![Figure 14](figures/exp_pdf_two_column.png)

**Figure 14.** A limitation on the generic (PDF) path. On a clean two-column PDF, Global (left) zigzags, XY-Cut (center) is correct, but THR (right) over-splits into upper/lower bands and fails to read the left column to completion (τ 0.81). We report this weakness honestly; it is resolvable by extending center-line column splitting to the generic path.

**Threshold sensitivity.** Constants such as divider confidence (0.70), width ratios (0.62/0.68/0.76), gap thresholds, and the strict-alignment ratio (0.90) are empirically set. They are scaled to page size for some resolution invariance, but may need re-tuning at extreme aspect ratios. The parameter table in Appendix A is a starting point for reproduction/tuning.

**Generalization.** Thanks to format dispatch, a new format can be added by extending only the routing without touching existing strategies.

**Threats to validity.** *Internal:* the primary evidence of accuracy is ground-truth Kendall τ (Table 1); diagnostic metrics are affected by repair intervention and are not direct evidence of accuracy, so they serve only as an auxiliary signal. *External:* the threshold constants are tuned to a slide/business-document corpus, so transfer to other domains (newspapers, magazines, sheet music, engineering drawings) requires separate validation. *Construct:* this evaluation uses the **unambiguous ground truth** of a synthetic benchmark, so there is no inter-annotator ambiguity; the key threat is instead whether the synthetic pages adequately represent the diversity of real documents (§6.2). Ambiguous-order pages are excluded per the §3 assumption, and extension to real documents should additionally report inter-annotator agreement (IAA). *Statistical:* all quantitative results are reported with page-level bootstrap 95% confidence intervals (fixed seed).

---

## 8. Conclusion

This paper presented THR, a deterministic algorithm that reconstructs the **human reading order** from all the elements of a page extracted by OCR/layout detection. THR integrates layout structure, center lines, numbering, and borders as first-class cues to hierarchically zone the page into major zone → band → column → section → leaf, verifies and repairs the visual monotonicity and zone-completion invariants, and demotes the VLM to a reviewer inside deterministic zones to structurally block hallucination. On a controlled synthetic benchmark THR surpasses both a global ordering and a pure XY-Cut (Kendall τ 0.98), with the gain concentrated on degenerate overlapping-bbox layouts (THR τ 1.00 vs. baselines 0.62). The most important take-away is that **"reading order can be reconstructed not by learning but by verifiable structural rules, and those rules must imitate the human's region-by-region reading."** Future work includes (i) automatic calibration of thresholds, (ii) weakly-supervised evaluation using diagnostic signals, and (iii) extension to multilingual and vertical-writing documents.

---

## Reproducibility Statement

THR is a learning-free deterministic algorithm. It produces the same output for the same input element set and the same parameters (Appendix A). To reproduce the evaluation, one needs (1) the page element extraction results (bbox·text·source), (2) the ground-truth order (auto-assigned at generation for this synthetic benchmark; human labels for real documents), (3) the §6 evaluation script (`experiments/run_eval.py`), and (4) the parameter table. If VLM assistance is used, record the model, version, prompt, and seed together. Since the source text preserves the deterministic source in all cases, VLM non-determinism does not change the text content itself.

## Ethics Statement

THR is document serialization post-processing and does not newly collect personal data. However, since input documents may contain sensitive information, care must be taken so that raw text does not excessively remain in processing logs and diagnostics. To keep humans from over-trusting the automatic serialization, the system exposes repairs and diagnostics together to preserve reviewability.

---

## References

[1] G. Nagy and S. Seth, "Hierarchical representation of optically scanned documents," in *Proc. 7th Int. Conf. Pattern Recognition (ICPR)*, 1984, pp. 347–349.

[2] J. Ha, R. M. Haralick, and I. T. Phillips, "Recursive X-Y cut using bounding boxes of connected components," in *Proc. 3rd Int. Conf. Document Analysis and Recognition (ICDAR)*, 1995, pp. 952–955.

[3] Y. Xu, M. Li, L. Cui, S. Huang, F. Wei, and M. Zhou, "LayoutLM: Pre-training of text and layout for document image understanding," in *Proc. ACM SIGKDD*, 2020, pp. 1192–1200.

[4] Z. Wang, Y. Xu, L. Cui, J. Shang, and F. Wei, "LayoutReader: Pre-training of text and layout for reading order detection," in *Proc. EMNLP*, 2021, pp. 4735–4744.

[5] Z. Shen, R. Zhang, M. Dell, B. C. G. Lee, J. Carlson, and W. Li, "LayoutParser: A unified toolkit for deep learning based document image analysis," in *Proc. ICDAR*, 2021, pp. 131–146.

[6] X. Zhong, J. Tang, and A. Jimeno-Yepes, "PubLayNet: Largest dataset ever for document layout analysis," in *Proc. ICDAR*, 2019, pp. 1015–1022.

[7] G. Kim, T. Hong, M. Yim, J. Nam, J. Park, J. Yim, W. Hwang, S. Yun, D. Han, and S. Park, "OCR-free document understanding transformer (Donut)," in *Proc. ECCV*, 2022, pp. 498–517.

[8] J. Poznanski, A. Rangapur, J. Borchardt, J. Dunkelberger, R. Huff, D. Lin, C. Wilhelm, K. Lo, and L. Soldaini, "olmOCR: Unlocking trillions of tokens in PDFs with vision language models," Allen Institute for AI, arXiv:2502.18443, 2025.

---

## Appendix A. Key Parameters

| Symbol/constant | Value | Role |
|---|---|---|
| Figure-absorption anchor min area | 800.0 | Minimum area for an inline anchor candidate |
| Figure min area | 1200.0 | Minimum area of a figure subject to overlap suppression |
| Figure overlap threshold | 0.45 | Overlap ratio for absorbing a block into a figure |
| Figure bbox expansion ratio | 0.006 | Expansion ratio to capture near-boundary elements |
| Strict-axis alignment ratio | 0.90 | Axis-overlap threshold for same-row/column judgment |
| Divider acceptance confidence | ≥ 0.70 | Lower bound for accepting a horizontal divider |
| Divider valid y ratio | 0.025–0.975 | Exclude top/bottom margins |
| Whitespace-band coverage cap | 0.20 | Upper bound on horizontal occupancy of a divider candidate |
| Rule width ratio | ≥ 0.68 | Visible horizontal-line judgment |
| Banner width ratio | ≥ 0.76 | Full-width header/banner judgment |
| band header width ratio | ≥ 0.62 | Full-width header (title) judgment |
| Center gap threshold | max(24, 0.065·W) / max(36, 0.11·seg) | Column cut gap |
| Panel edge gap | max(16, 0.03·W) | Column-start gap |
| Row tolerance | max(4, 0.6·min_h) | Grouping into the same visual row |
| relaxed max crossing ratio | 0.20 | Allowed ratio of elements crossed by the cut line |
| Recursion depth cap | 8 | XY-Cut++ recursion limit |
| Transition tolerance (x, y) | (max(3, 0.05·min_w), max(3, 0.20·min_h)) | Margin for illegal-transition judgment |

## Appendix B. Diagnostics Catalog

| Code | Severity | Trigger condition | Interpretation |
|---|---|---|---|
| `pptx_backward_transition_repaired` | warning | Backward-transition repair in a zone | Input layout reads backward visually |
| `pptx_strict_axis_monotonicity_repaired` | warning | Same row/column strict backtrack repaired | Fine-alignment error corrected |
| `pptx_reading_zone_reentered` | warning | Re-entry into a left zone | Signal of zone-completion violation |
| `pptx_note_annotation_not_last` | warning | Annotation before body | Annotation-after-body rule violated |
| `pptx_reading_zone_transition_violation` | warning | Residual backward transition in a zone | Violation remaining after repair |
| `pptx_vllm_order_zone_guarded` | warning | VLM order blocked by the guard | VLM proposal discarded as illegal |

## Appendix C. Pseudocode

```text
function THR_reading_order(page):
    blocks ← collect_and_normalize(page)        # number merge, fragment anchor, figure absorb
    switch source_type(page):
        case DOCX/DOCS:  order ← preserve_ooxml_order(blocks)
        case XLSX/XLS/CSV: order ← spreadsheet_region_order(blocks)
        case PPTX:
            zones ← detect_major_zones(blocks)            # stage 1: horizontal divider
            for zone in zones:
                titles, bands, notes ← split_band_header(zone)   # stage 2
                emit(titles)
                for band in bands:
                    for column in detect_columns(band):          # stage 3: center line / vertical line
                        for section in detect_sections(column):
                            emit(xy_cut_pp(section))             # stage 4: leaf LTR-TTB
                emit(notes)                                       # annotations last
            order ← apply_vllm_guard(order)                      # in-zone reviewer
            order ← repair_backward_transitions(order)           # invariant repair
            diagnostics ← validate_zone_order(order)
        default: order ← region_xy_cut(blocks)
    assign reading_order indices; build page_markdown from order
    return order, diagnostics
```

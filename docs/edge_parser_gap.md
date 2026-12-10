# FinReportParser：继续提升解析性能要做什么，和顶尖边缘解析器差在哪

**Kind:** analysis (no parser/OCR/VLM/routing implementation)  
**Date:** 2026-08-26  
**In-repo numbers:** copied unchanged from `README.md`, `docs/architecture.md`, `docs/quality_modes.md`, `docs/olmocr_bench.md`, `docs/bench/olmocr_bench_stage_summary.md`, `docs/bench/bench_summary.json`, `docs/bench/lite_metrics.json`, `docs/bench/large_eval_summary.md`, `docs/vertical_eval.md`.  
**Competitor numbers:** published 2025–2026 scores. Vendor/paper numbers are **not** a same-harness re-run of this repo (different dates, full 1,403-PDF bench vs this repo’s 512-test subset, usually GPU).

---

## Status update (2026-12)

The P0–P4 CPU items below have since been implemented and verified in-repo:

- **P0 scans**: higher-resolution render, autocontrast/unsharp preprocess, one 300-DPI retry, fail-closed merge when OCR is a stub.
- **P1 formulas**: per-span bboxes, profile-aware image-formula budget, whole-equation/acronym-safe `$...$` wrapping.
- **P2 tables**: thin-`TABLE_CANDIDATE` structure fallback, non-factor header preservation, chart-axis/legend rejection, IoU dedupe, adjacent row-fragment stitching, caption-aware cross-page merge.
- **P3 present**: header/footer filtering keeps top-band titles, subtitles, continuation captions, and mid-page repeated labels; output/cache writes are atomic.
- **P4 order**: full-width banner mask for formulas; `$...$` insertion no longer reorders tokens.
- **Tooling**: `scripts/audit_text_recall.py` + CI fixture recall gate (1.000); Rust lite preserves per-page boundaries.

Still open: a fresh 512-test olmOCR-Bench run (external corpus) and optional GPU document-VLM on `quality`. The numbers in this document remain the pre-implementation analysis baseline.

---

## How to read this file

A reader should be able to answer two questions from this document alone:

1. **What to do next** (prioritized, mapped to the weakest in-repo categories).
2. **How far** FinReportParser is from MinerU 2.5/3.x, Marker 2, Docling, PaddleOCR-VL / PP-StructureV3 (and olmOCR-2 as a GPU-VLM ceiling).

**Quality and speed are reported separately.** This project is already fast on digital text. The quality hole is scans / math / tables / missing-content (`present`).

**Do not subtract 54.32 from 76.0.** FinReportParser **54.32%** is the **512-test subset** (`max_quality`). Published Marker 2 **76.0%**, MinerU2.5 **~75%**, Docling **~50%**, PaddleOCR-VL **~80**, olmOCR-2 **82.4%** are **full** olmOCR-Bench (1,403 PDFs / ~7,010–8,400 tests) on different dates and (usually) GPUs.

Local re-bench of Marker / MinerU / Docling was attempted on `tests/fixtures/sample_digital.pdf` via `scripts/olmocr_bench_{marker,mineru,docling}.py`. All three CLIs are missing in this environment (`marker_single`, `magic-pdf`, `docling`). **No invented local leaderboard.**

---

## 1. Current in-repo parse quality and speed

### 1.1 Quality — olmOCR-Bench 512-test subset

From `docs/bench/olmocr_bench_stage_summary.md` (2026-08-02, `scripts/olmocr_bench_parse.py --profile max_quality` + `scripts/olmocr_bench_score.py`):

The file states the target is **olmOCR-Bench（512 个单元测试，7 个 jsonl 文件）**. That is **not** the full 7,010-test bench.

| Metric | Value (verbatim) |
|---|---|
| Overall | **54.32%** |
| vs initial baseline | 26.83% → 54.32% (**+27.49**) |
| vs PyMuPDF (same file / README) | **54.32%** vs **16.57%** |

README Benchmark Summary repeats: olmOCR-Bench (layout) **54.32%** | PyMuPDF 16.57%.

#### Per-jsonl (latest, round 7 `max_quality`)

| jsonl 文件 | 初始基线 | 最新分数（第 7 轮 max_quality） | 相对基线提升 |
|---|---|---|---|
| `arxiv_math.jsonl` | 0.00% | **63.49%** | **+63.49%** |
| `headers_footers.jsonl` | 44.44% | **92.59%** | **+48.15%** |
| `long_tiny_text.jsonl` | 50.00% | **58.82%** | **+8.82%** |
| `multi_column.jsonl` | 57.78% | **64.44%** | **+6.66%** |
| `old_scans.jsonl` | 13.24% | **11.76%** | -1.48% |
| `old_scans_math.jsonl` | 0.71% | **36.43%** | **+35.72%** |
| `table_tests.jsonl` | 21.62% | **52.70%** | **+31.08%** |

#### Per-type

| 测试类型 | 初始基线 | 最新得分 |
|---|---|---|
| `absent` | 50.79% | **92.06%** |
| `math` | 0.49% | **45.32%** |
| `order` | 39.39% | **45.45%** |
| `present` | 33.02% | **34.91%** |
| `table` | 21.62% | **52.70%** |

**Weakest (verbatim):** `old_scans` **11.76%** (regressed vs 13.24% baseline), `present` **34.91%**, `math` **45.32%**, `table` **52.70%**, `order` **45.45%**.  
**Strengths:** `headers_footers` / `absent` ~92% (`headers_footers.jsonl` **92.59%**, `absent` **92.06%**).

### 1.2 Quality — digital financial corpus completeness

From `docs/bench/large_eval_summary.md` / `docs/bench/large_eval_metrics.json` (profile `lite`):

- Doc accuracy **100%** (**407/407** non-exempt; 1 blank fixture exempt)
- Mean token recall **1.0**
- ZH 206/206 · EN 201/201 · crashes 0
- Meets ≥99.99%: True

This is **synthetic digital** financial PDFs + fixtures, token-containment, **not** olmOCR-Bench. It shows the text-layer path is complete on born-digital reports. It does **not** cover scans, math, or wireless image tables.

### 1.3 Speed / RAM — profiles (README)

From `README.md` Profiles:

| Profile | RAM | Per-page speed |
|---|---|---|
| `lite` | ~140 MB | **~50 ms** |
| `balanced` | ~2 GB | **~3 s** |
| `quality` | ~4 GB | **~8 s** |

Hard constraint: CPU-first laptop, **16 GB RAM** (README benchmark note; `docs/architecture.md` memory co-residency matrix). “Heavy models (PP-StructureV3, VLM, MinerU) are never loaded simultaneously.”

From `docs/bench/` lite sample (36-page digital 转债 report, not shipped in-repo):

| Source | profile | seconds | peak RSS | pages |
|---|---|---|---|---|
| `docs/bench/bench_summary.json` | lite | **1.668** | **132.5 MB** | **36** |
| `docs/bench/lite_metrics.json` | lite | **1.713** | **135.8 MB** | **36** |
| `docs/bench/bench_summary.json` | balanced | **1.676** | **179.2 MB** | **36** |

Implied lite ≈ 46–48 ms/page, matching README ~50 ms. That sample’s tables are all `text_layer` (40 GFM tables) — OCR/structure did not fire — so **balanced 1.676 s here is not the README ~3 s/page complex-page cost**.

`docs/quality_modes.md` (CLI `--mode`, not the README profile names): Fast under 1GB; Balanced peaks ~8–10GB during table structure; Max-Quality can exceed 12GB. Profile alias: `max_quality` → `quality` (`src/finreportparser/profiles.py`).

---

## 2. Comparison set (local / edge parsers)

Primary set: **MinerU 2.5/3.x (pipeline vs VLM)**, **Marker 2**, **Docling**, **PaddleOCR-VL / PP-StructureV3**.  
**olmOCR-2** is a **GPU-local VLM ceiling only**. Cloud APIs (Mistral OCR, GPT, Gemini) are a one-line ceiling, not ranked.

All competitor scores below are **published**, **not** a same-harness re-run of this repo.

| System | Path | CPU-laptop vs GPU-VLM | Published olmOCR-Bench | Published OmniDocBench | Throughput (published) |
|---|---|---|---|---|---|
| **FinReportParser** `max_quality` | Page-router pipeline: PyMuPDF text → optional PaddleOCR / PP-StructureV3 / Pix2Text / SmolVLM-256M | **CPU-first**, 16 GB, no full-page heavy VLM | **54.32% on 512-test subset** | not published | lite ~50 ms/page; balanced ~3 s/page; quality ~8 s/page |
| **Marker 2 balanced** | Surya VLM layout + selective full-page OCR when text is bad | **GPU** (Surya) | **76.0%** overall, 83.5% born-digital ([Datalab](https://www.datalab.to/blog/marker-2), Jul 2026) | Marker-1.8.2 **71.30** (v1.5 papers); Marker pipeline **78.44** (v1.6 leaderboard) | **2.9 pg/s on one B200** |
| **Marker 2 fast** | rf-detr/onnx layout + pdftext, surgical VLM | **CPU or GPU** | **66.6%** | — | 7.4 pg/s (B200, Datalab) |
| **Marker 2 `--disable_ocr`** | Pure text layer | **CPU** | **43.6%** | — | 23.7 pg/s |
| **MinerU pipeline** (2.x/3.x) | DocLayout-YOLO + OCR + structure | GPU-preferred (CPU possible, slow) | **72.7%** overall, 83.3% digital ([Datalab](https://www.datalab.to/blog/marker-2); secondary sources label MinerU 3.4 pipeline) | MinerU2-pipeline **75.51** (v1.5); MinerU-Pipeline **86.47** (v1.6) | **0.54 pg/s on B200** |
| **MinerU 2.5 VLM** (1.2B) | Decoupled document VLM | **GPU-VLM** (4090/A100/H200 in paper) | **75.2 ± 1.1** MinerU 2.5.4 (author `*` in [olmOCR 2](https://arxiv.org/html/2510.19817v1) / [Ai2 README](https://github.com/allenai/olmocr/blob/main/README.md)) | **90.67** (v1.5) / **93.04** (v1.6); Pro **95.75** | 1.70 pg/s 4090 · 2.12 A100 · 4.47 H200 |
| **Docling** default | Layout + TableFormer + optional OCR | **CPU-viable** | **50.3%** overall, 64.0% digital ([Datalab](https://www.datalab.to/blog/marker-2)) | Evaluated (`docling-layout-heron`); Paddle docs quote Docling-2.14.0 overall edit 0.589 EN / 0.909 ZH | **2.1 pg/s on B200**; older report 3.1 s/page x86 CPU |
| **PP-StructureV3** | Pipeline structure (this repo’s default table backend) | CPU/GPU pipeline | not published as a standalone overall here | **86.73** overall (v1.5 papers) | pipeline; not a VLM |
| **PaddleOCR-VL** 0.9B | Specialized document VLM | **GPU-VLM** (edge-sized) | **80.0 ± 1.0** (author `*` in olmOCR 2 / Ai2 README) | **92.86** (v1.5) / **94.18** (v1.6); 1.5 **94.93**; 1.6 **96.34** | GPU 0.9B |
| **olmOCR-2** (ceiling) | 7B full-page VLM | **GPU-VLM only** (≥12 GB VRAM) | **82.4 ± 1.1** ([paper](https://arxiv.org/html/2510.19817v1), [README](https://github.com/allenai/olmocr/blob/main/README.md)) | olmOCR ~81.79 (v1.5) / 85.74 (v1.6) | FP8 ~3400 tok/s on H100 |

**Cloud one-liner (not ranked):** Datalab table places Gemini Flash 3.5 at 76.4% and hosted Chandra 2 at 85.8%; Allen AI table places Mistral OCR API at 72.0 ± 1.1. Those are API ceilings, not edge parsers.

---

## 3. Two gaps: quality vs speed/resources

### 3.1 Why digital pages are already fast (shipped router — no code changes)

Quoted from shipped code, not from a new benchmark.

`pipeline/method_select.py` (MinerU-style `auto|txt|ocr`): digital documents with rich text default to **`txt`**. OCR only if `needs_ocr` or mostly empty pages (`need_ocr_n / n >= 0.5` or `empty_text_n / n >= 0.6`). `page_wants_ocr` under `txt` is **always False**.

`pipeline/page_router.py`:

- `TEXT_RICH` (long digital text, no `needs_ocr`, no images) → **no OCR, no structure, no VLM** in `balanced`.
- `SCANNED` / `needs_ocr` → OCR.
- `TABLE_CANDIDATE` → structure (PP-StructureV3), not VLM in balanced (“major speed win”).
- `MAX_QUALITY` still **skips OCR on digital text-rich / table pages** (“avoid burning OCR on digital text-rich / table pages — quality loss”).
- Lite profile (`profiles.py`): `allow_ocr=False`, `allow_structure=False`, `allow_vlm=False` → text layer only.

`docs/architecture.md`: coarse route then fine extract (`page_router` then text tables → OCR → structure → VLM); 16 GB co-residency matrix.

**Consequence:** on born-digital financial PDFs this repo is in the **lite ~50 ms/page / ~140 MB** regime (and 407/407 complete). That is **faster than** published GPU pipeline throughputs *per page on a laptop*, and in the same *quality band* as Marker `--disable_ocr` (43.6% full bench) / Docling (50.3%) — with the important caveat that 54.32% is a subset. The product problem is **not** “make digital text faster”. It is “do not fall over when the router must leave the text layer”.

### 3.2 Quality gap (by category)

Published full-bench category scores are **directional**, not exact deltas vs the 512-test subset.

| Hole (this repo, subset) | FinReportParser | Marker 2 balanced (full, Datalab) | MinerU 2.5.4 VLM (full, author `*`) | PaddleOCR-VL (full, author `*`) | olmOCR-2 (full, Ai2) | Docling (full, Datalab) |
|---|---|---|---|---|---|---|
| **Overall** | **54.32% (512 tests)** | 76.0% | 75.2 ± 1.1 | 80.0 ± 1.0 | 82.4 ± 1.1 | 50.3% |
| `old_scans` | **11.76%** (regressed from 13.24%) | 43.2 | 33.7 | 37.8 | 47.7 | (in 50.3 overall; no per-cat in Datalab table) |
| `present` | **34.91%** (+1.89 from 33.02 — almost flat) | n/a (not a jsonl in their table) | n/a | n/a | n/a | n/a |
| `math` / arXiv math | **45.32%** type; jsonl `arxiv_math` **63.49%**; `old_scans_math` **36.43%** | arXiv math **83.9**; old scans math **63.8** | 76.6 / 54.6 | 85.7 / 71.0 | 83.0 / 82.3 | — |
| `table` | **52.70%** | 73.4 | **84.9** | 84.1 | 84.9 | — |
| `order` | **45.45%**; jsonl `multi_column` **64.44%** | multi column 76.6 | 78.2 | 79.9 | 83.7 | — |
| headers/absent (strength) | **92.59% / 92.06%** | 95.9 | 96.6 | 97.0 | 96.1 | — |

**How far, in words (not fake subtraction):**

- **Vs Docling (CPU-class peer):** same *ballpark* on published overall (50.3% full vs 54.32% subset). Docling is the only primary comparator that is **CPU-viable by design**. FinReportParser is stronger on digital financial completeness (407/407) and header/footer stripping; it has **not** demonstrated Docling’s multi-format RAG surface. On olmOCR-Bench, neither is in the Marker/MinerU/PaddleOCR-VL cluster.
- **Vs Marker 2 / MinerU pipeline (GPU pipelines that still read the text layer):** the architectural cousins. Published overall **72.7–76.0%** full bench vs **54.32%** subset. The visible category chasm is **old_scans (11.76 vs 33–43)**, **tables (52.70 vs 73–85)**, **math (45.32 / 36.43 vs 54–84)**. Born-digital, Marker and MinerU pipeline are tied ~83%; this repo’s digital corpus is already 407/407 — so the remaining Marker/MinerU lead is **scan + formula + table structure**, not “can we extract 茅台年报 text”.
- **Vs PaddleOCR-VL 0.9B (small document VLM):** published **80%** olmOCR-Bench / **92–96** OmniDocBench. This is the **closest “optional quality-profile VLM”** in size. It is still GPU. Tables 84.1 and old-scans-math 71.0 are the recipe this repo does not have on CPU Pix2Text + PP-StructureV3.
- **Vs MinerU 2.5 VLM / olmOCR-2:** GPU-VLM ceiling. **75–82%** olmOCR-Bench, OmniDocBench 90+. Out of the default product envelope (“不做全页重型 VLM 推理”, stage summary). Useful as an upper bound: even 7B VLMs still sit at **old_scans ~48%**. Nobody “solved” degraded scans; this repo’s **11.76%** is just much further behind.

OmniDocBench (different metric: Overall = ((1−text edit)×100 + table TEDS + formula CDM)/3) for **pipeline** tools: PP-StructureV3 **86.73**, MinerU pipeline **75.51–86.47**, Marker-1.8.2 **71.30**. FinReportParser already *calls* PP-StructureV3 on table pages — the gap is **when the router never reaches a strong OCR/structure/formula engine** (scans, image tables, math), not the absence of the Paddle table backend name.

### 3.3 Speed / resource gap

| Regime | FinReportParser (README / `docs/bench`) | Published GPU | What it means |
|---|---|---|---|
| Digital text-layer | lite **~50 ms/page**, **~140 MB**; sample **~1.7 s / ~140 MB / 36 pages** | Marker no-OCR 23.7 pg/s on B200 (~42 ms/page, different machine) | Digital path is **already competitive**. Do not spend the next cycle here. |
| Complex / OCR-on | balanced **~3 s/page**, ~2 GB; quality **~8 s/page**, ~4 GB | Marker balanced **2.9 pg/s** (~345 ms/page) on **B200**; MinerU pipeline **0.54 pg/s** (~1.85 s/page) on B200; Docling **2.1 pg/s** on B200 | On a **16 GB CPU laptop**, ~3–8 s/page is the honest cost of Paddle/Pix2Text/SmolVLM. GPU pipelines are 5–60× faster *on datacenter GPUs*, not on this SKU. |
| RAM | 16 GB hard cap; never co-reside Structure+VLM+MinerU | MinerU VLM 8 GB VRAM floor; olmOCR-2 ≥12 GB VRAM; Marker balanced wants a VLM server | A full-page 7B VLM is **incompatible** with the default envelope. A **0.9B** VLM on the **quality** profile only is the only VLM-shaped option that might fit. |

**Speed conclusion:** vs top *edge* parsers, FinReportParser is **ahead on digital CPU latency/RAM**, **behind on GPU throughput when OCR is on**, and **must not trade the 16 GB CPU default for a 7B VLM** to chase 82%. Quality work has to stay in the lite/balanced CPU budget unless a bullet is explicitly **optional GPU**.

---

## 4. Prioritized next-work list (recommend, do not implement)

Default stays **CPU-first / no full-page heavy VLM**. Optional GPU is labeled.

### P0 — Scan / OCR path → `old_scans` **11.76%** (regressed vs **13.24%**)

This is the only category that **went backwards**. Round 2 already “triggered OCR on empty text layer”; round 7 still lost 1.48 points. Competitors’ published old-scans sit **33–48%**.

Do next (CPU):

1. Treat `PageClass.SCANNED` as a **full-page OCR** job, not a sparse-region job: render at higher DPI, deskew/denoise, run PaddleOCR (already in-tree) with a scan-specific preprocess (`image_prep`), keep the digital text layer **off** so garbage embedded text cannot win.
2. Add a **quality gate** that fails closed when OCR char-count is still tiny on a scanned page (today `present` **34.91%** says content is simply missing).
3. Re-run the **512-test subset** `old_scans.jsonl` after any OCR change; a regression vs 13.24% must be treated as a release blocker.

Do **not**: turn on full-page VLM in `lite`/`balanced`.

### P1 — Formula path → `math` **45.32%**, `old_scans_math` **36.43%**, `arxiv_math` **63.49%**

Pix2Text in a CPU subprocess + LaTeX normalize already moved math from 0.49% → 45.32%. Marker balanced is **83.9 / 63.8** on the two math jsonls; PaddleOCR-VL **85.7 / 71.0**. The remaining hole is **detection + wrapping + scan-math**, not more Unicode tables.

Do next (CPU):

1. Tighten **when** a span is wrapped in `$...$` (olmOCR MathTest is substring-normalized). False wraps break `order`; missed wraps fail `math`.
2. Route isolated formulas to Pix2Text more aggressively on `arxiv_math` pages; keep inline heuristic (`formula_backend: l1`) for digital financial pages so balanced does not pay Pix2Text on every 研报.
3. For `old_scans_math`, run formula OCR **after** scan preprocess (P0), not on raw page images.

### P2 — Image / wireless tables → `table` **52.70%**

Round 6–7 already added gap-tolerant text tables and wireless image-table OCR in `max_quality`. MinerU 2.5.4 tables **84.9**, PaddleOCR-VL **84.1**, Marker 2 **73.4**. This repo’s digital GFM path is fine (40/40 text-layer tables on the 转债 sample; broker fixtures). The miss is **image tables and borderless grids**.

Do next (CPU):

1. On `TABLE_CANDIDATE` with thin text, **always** run PP-StructureV3 (already the default table backend) plus the wireless-OCR fallback; do not let `structure_only_if_text_weak` skip a captioned `表 N` page.
2. Keep GenBank/numeric repair; add a **cell-occupancy** gate so empty OCR tables cannot replace a denser text-layer table (balanced already prefers text tables — do not invert that on digital pages).
3. Cross-page merger is in-tree; verify it on olmOCR table tests that span regions, not new corpora.

### P3 — Missing-content recovery → `present` **34.91%** (almost flat vs 33.02%)

`present` is “this string must appear”. Header/footer stripping is already **~92% `absent`**. The failure mode is **never extracted**, not over-stripped (if it were over-strip, `absent` would not be 92%). Likely: dropped regions (figures-as-text, tiny text, multi-column overflow, OCR empty).

Do next (CPU):

1. Log `present` failures by jsonl; the mix is probably `long_tiny_text` **58.82%** + `old_scans` + missed figure captions.
2. For `long_tiny_text`, raise render DPI / do not downsample `image_max_edge` on those pages (quality profile already 768).
3. Do **not** weaken header/footer filters to chase `present` — `headers_footers` **92.59%** is a strength.

### P4 — Reading order → `order` **45.45%**, `multi_column` **64.44%**

N-column gap clustering already landed (+6.06). Marker/MinerU/PaddleOCR-VL sit **76–84** on multi-column. Remaining misses: banners, sidebars, formula wraps breaking order tests (stage summary already warns “数学包裹不得影响文本顺序”).

Do next (CPU): keep column clustering; add a **full-width banner** mask (stage summary: “多栏分栏算力屏蔽全宽 banner”) and unit-test that `$...$` insertion does not reorder tokens.

### P5 — Optional small document-VLM on **quality profile only** (optional GPU)

Only if P0–P4 leave a ceiling. Candidate: **PaddleOCR-VL 0.9B** (already a `--vlm-backend paddle_vl` hook) or MinerU2.5 1.2B **subprocess** (already `ocr/mineru_backend.py`, AGPL, extra). Label **optional GPU**. Never default; never `lite`/`balanced`.

Do **not**: olmOCR-2 7B, Marker balanced+Surya server, or any full-page heavy VLM as the default. Stage summary hard constraint stands: “不做全页重型 VLM 推理；Pix2Text 仅针对公式与扫描页”.

### Explicit non-work

- Re-running full 1,403-PDF / 7,010-test olmOCR-Bench as a product claim (keep the 512-test subset until the holes above move).
- Ranking Mistral/GPT/Gemini as edge parsers.
- Speeding up the digital text layer further.
- Training a new foundation model.
- Claiming a new overall number in README.

---

## 5. Direct answers

### 继续提升解析性能要做什么

Treat **性能** as two tracks:

- **Speed:** already done for the target SKU on digital pages (lite ~50 ms, ~140 MB, 36p ~1.7 s). Balanced ~3 s and quality ~8 s are the OCR/structure tax on a 16 GB CPU box. Do not “optimize” by loading a datacenter VLM.
- **Quality:** work the holes in order **scan OCR (P0) → formulas (P1) → image/wireless tables (P2) → `present` recovery (P3) → reading order (P4)**. Optional **0.9B document-VLM on `quality` only (P5, GPU)**.

Success metric: move the **512-test subset** categories without regressing `absent`/`headers_footers` ~92% or 407/407 digital completeness. Publish subset numbers as subset numbers.

### 和顶尖边缘解析器有什么差距

| Peer | Gap (honest) |
|---|---|
| **Docling** (CPU, MIT) | Similar published overall band (50.3% full vs 54.32% subset). Docling is the CPU-class peer. FinReportParser wins digital financial completeness and HF strip; both lose to GPU pipelines on scans/math/tables. |
| **Marker 2** | On GPU, Marker balanced is the pipeline SOTA Datalab publishes (**76.0%**, 2.9 pg/s B200). Fast CPU mode is **66.6%**; no-OCR CPU **43.6%**. FinReportParser’s default envelope is closer to Marker **fast/no-OCR** than to **balanced GPU**. The quality gap to chase is Marker’s scan/math/table stack, not its B200 throughput. |
| **MinerU pipeline** | Same architecture family (this repo borrowed `auto\|txt\|ocr`, content_list, page route). Published **72.7%** / 0.54 pg/s GPU. Tables are their published strength (**84.9** on the VLM row). AGPL + GPU + RAM floor — not a drop-in. |
| **MinerU 2.5 VLM** | Different product (1.2B GPU VLM). **~75%** olmOCR-Bench, **~90+** OmniDocBench. Ceiling, not the default path. |
| **PP-StructureV3** | Already wired as `--table-backend paddle`. OmniDocBench **86.73** is the *engine* score, not this repo’s end-to-end score. The gap is **routing/coverage** (when it never runs), not “we need a different table brand name”. |
| **PaddleOCR-VL** | Best **small** VLM published on olmOCR-Bench (**~80**). Natural optional-GPU upgrade on `quality`. |
| **olmOCR-2** | GPU 7B ceiling **82.4%**. Old scans still ~48%. Do not copy. |

**One sentence:** FinReportParser is a **CPU-first digital-text specialist** (50 ms/page, 407/407, ~92% headers) whose **512-test olmOCR-Bench 54.32%** sits near **Docling’s published 50.3%** and far from **GPU pipeline/VLM 73–82%**, because **`old_scans` 11.76%, `present` 34.91%, `math` 45.32%, `table` 52.70%, `order` 45.45%** never leave the text-layer happy path.

---

## Sources

In-repo: `README.md`; `docs/architecture.md`; `docs/quality_modes.md`; `docs/olmocr_bench.md`; `docs/vertical_eval.md`; `docs/bench/olmocr_bench_stage_summary.md`; `docs/bench/bench_summary.json`; `docs/bench/lite_metrics.json`; `docs/bench/large_eval_summary.md`; `docs/bench/large_eval_metrics.json`; `src/finreportparser/pipeline/page_router.py`; `src/finreportparser/pipeline/method_select.py`; `src/finreportparser/profiles.py`.

External: [Marker 2 blog](https://www.datalab.to/blog/marker-2); [Marker README](https://github.com/datalab-to/marker/blob/master/README.md); [olmOCR 2 paper](https://arxiv.org/html/2510.19817v1); [allenai/olmocr README](https://github.com/allenai/olmocr/blob/main/README.md); [MinerU2.5 paper](https://arxiv.org/html/2509.22186v2); [OmniDocBench](https://github.com/opendatalab/OmniDocBench); [PaddleOCR-VL paper](https://arxiv.org/html/2510.14528v4); [PP-StructureV3 docs](https://paddlepaddle.github.io/PaddleOCR/main/en/version3.x/algorithm/PP-StructureV3/PP-StructureV3.html); [Docling technical report](https://arxiv.org/html/2408.09869v4).

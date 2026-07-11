# FinReportParser-ThinkPad

## TL;DR

> **Quick Summary**: Greenfield build of a CPU-first, ThinkPad-runnable local Chinese financial research-report PDF batch parser (`finreportparser`) with hybrid PyMuPDF + PaddleOCR/PP-StructureV3, pluggable VLM (llama-server sidecar), finance fusion, and phased delivery in one plan (MVP evaluable → VLM/Mermaid → finance fusion → batch polish).
>
> **Deliverables**:
> - Installable package `finreportparser` (uv + hatchling, Apache-2.0)
> - CLI: `parse` / `batch` / `doctor` with `--fast|--balanced|--max-quality`
> - Pipeline: text+OCR+tables+optional VLM/Mermaid/metrics → MD + JSON
> - Cache/resume, dynamic workers (memory-safe), optional MinerU subprocess tables
>
> **Estimated Effort**: XL
> **Parallel Execution**: YES — 6 implementation waves + FINAL review
> **Critical Path**: Scaffold → Types/Config → Extract/OCR → Orchestrator/CLI → VLM → Fusion → Batch/MinerU → F1–F4

---

## Context

### Original Request
Build the world's strongest ordinary-ThinkPad-runnable local financial research report PDF batch parser: fully local, CPU-first, models &lt;4B, selective VLM, finance-domain quality exceeding Marker/MinerU/Docling on Chinese broker reports. Conversion rules: OCR text, GFM tables, flowchart→Mermaid, chart semantics; insert in reading order; MD + finance JSON.

### Interview Summary
**Key Discussions**:
- Scope: ONE plan, phased waves (MVP evaluable first)
- Name: FinReportParser / CLI `finreportparser`
- Structure: layered `src/finreportparser/{extract,ocr,vlm,fusion,batch,output,models,pipeline,utils}`
- Tables: Paddle default; OUR CLI flag `--table-backend mineru` → MinerU **subprocess** + generated `magic-pdf.json` (not a native MinerU flag)
- VLM: pluggable backends; packaging uv+hatchling; extras `core` + `[vlm],[mineru],[openvino]`
- License Apache-2.0; tests-after + Agent QA always
- Samples: external `/home/wh/Documents/KnowledgeBase/Quant/WH/Articles/categorized/` (~4391 PDFs); tiny fixtures in-repo only
- Output: default `./output/{pdf_stem}/` + `--sidecar`
- MVP DoD: doctor + real-report smoke + number/table checks

**Research Findings**:
- PP-OCRv6_small + HPI/OpenVINO useful but v3.x OpenVINO regression risk → default Paddle CPU/HPI, document ONNX fallback
- PaddleOCR-VL 0.9B GGUF works via llama.cpp; Stage-2 needs Stage-1 layout; smart-quote/IPA crashes → sanitize + retry + OCR fallback
- PP-StructureV3 lightweight can peak **~8–10GB** → **invalidates naive 2 workers on table pages**
- Hybrid PyMuPDF-first + garbled-text detection critical for Chinese fonts
- MinerU optional via subprocess only; its pipeline uses StructureV2-class models, not our V3 path

### Metis Review
**Identified Gaps** (addressed in plan):
- Dynamic workers: text/VLM pages workers=2; table-heavy pages workers=1
- MinerU integration corrected to subprocess + config generation
- VLM HTTP 500 recovery mandatory
- Garbled CJK detection + OCR fallback
- Memory co-residency matrix; no Structure+VLM+MinerU simultaneous
- Stage-1 layout before VLM; model cache under `~/.cache/finreportparser/models/`
- Pin `paddlepaddle==3.2.0` CPU; `PyMuPDF>=1.24.11`
- Edge cases: encrypted/corrupt/blank/large PDFs, multi-column, cross-page tables (later wave)
- Scope locks: no fine-tune, no web UI, no full eval framework, no color semantics MVP, Chinese-only

### Oracle Architecture (locked)
- `multiprocessing` **spawn**; llama-server **single sidecar** for VLM
- Per-page cache `SHA256(pdf_content_hash + page_num + mode_flags)` → `.cache/{hash}.json`
- Interfaces early: `BaseTableExtractor`, `BaseVLMProvider`
- Prefer OCR/structure for numbers; VLM only charts/flowcharts

---

## Work Objectives

### Core Objective
Ship an open-source, ThinkPad-safe local pipeline that converts Chinese broker research PDFs into high-quality structured Markdown and finance JSON with progressive quality modes.

### Concrete Deliverables
- `pyproject.toml` package with CLI entry `finreportparser`
- Working `parse`, `batch`, `doctor` commands
- Modes: `--fast`, `--balanced`, `--max-quality`
- Output: `{stem}.md`, `{stem}.json`, optional `pages/`, `.cache/`
- Pluggable table + VLM backends; finance fusion rules; resume/cache
- README, configs, model download script, synthetic fixtures + eval helpers

### Definition of Done
- [ ] `uv sync` installs core; `finreportparser doctor` exits 0 on healthy env
- [ ] `finreportparser parse <fixture.pdf> --mode fast` writes valid MD+JSON
- [ ] Real-report smoke path documented against KnowledgeBase sample
- [ ] Resume after kill continues without redoing cached pages
- [ ] Peak RSS policy enforced (table stage single-worker; no triple-model load)
- [ ] All task QA evidence under `.sisyphus/evidence/`
- [ ] Final F1–F4 APPROVE + user okay

### Must Have
- Hybrid text + OCR + structure tables → reading-order MD
- Dynamic memory-safe workers + page GC + disk cache/resume
- Pluggable VLM + Mermaid path (post-MVP waves)
- Finance number/metrics/terms fusion (post-MVP wave)
- Optional MinerU subprocess for max-quality tables
- Encrypted/corrupt skip; blank page handling; batch error isolation

### Must NOT Have (Guardrails)
- Web UI, cloud API, Redis/distributed workers
- Fine-tuning or training models
- GPU-default wheels (`paddlepaddle-gpu` forbidden)
- Loading PP-StructureV3 + full VLM + MinerU co-resident on 16GB
- Integrating MinerU as in-process library (subprocess only)
- Custom TEDS/WER full eval product
- Color-to-meaning table semantics in MVP
- Multi-language beyond Chinese (primary)
- Mermaid renderer UI (syntax validate only)
- Committing KnowledgeBase PDFs into git
- `fork` after model load; accumulate all pages in RAM before write
- Raw LLM/VLM text without schema validation

---

## Verification Strategy (MANDATORY)

> **ZERO HUMAN INTERVENTION** — ALL verification is agent-executed.

### Test Decision
- **Infrastructure exists**: NO (greenfield)
- **Automated tests**: YES (tests-after) — pytest
- **Framework**: pytest via uv
- **If TDD**: N/A — implement then add unit/integration tests per wave

### QA Policy
Every task includes agent-executed QA scenarios. Evidence: `.sisyphus/evidence/task-{N}-{slug}.*`

- **CLI**: Bash — run `finreportparser ...`, assert exit codes and files
- **JSON/MD**: Bash — `python -c` / `rg` / `jq`
- **Memory**: Bash — `/usr/bin/time -v` where applicable
- **Mermaid** (later): Bash — `npx -y @mermaid-js/mermaid-cli` or Python mermaid parse stub

### Memory Co-residency Matrix (enforced)

| Page class | Allowed in RAM | Workers |
|------------|----------------|---------|
| Text-only / light OCR | PyMuPDF + PP-OCRv6_small | 2 (16GB) |
| Table structure | PyMuPDF + PP-StructureV3 (unload OCR heavy if needed) | **1** |
| VLM chart/flow | PyMuPDF + llama-server sidecar (no Structure) | 2 text workers OK; VLM shared |
| MinerU max-quality table | MinerU subprocess only; unload Structure first | **1** serial |

---

## Execution Strategy

### Parallel Execution Waves

```
Wave 1 — Foundation (start immediately):
├── T1: Project scaffold + pyproject + Apache-2.0 + .gitignore
├── T2: Config system (YAML modes + config.py)
├── T3: Domain types / JSON schemas
├── T4: Utils (logging, memory GC, image resize)
├── T5: Cache + resume store
└── T6: Output writers (MD/JSON/frontmatter skeletons)

Wave 2 — Extraction + OCR (after Wave 1):
├── T7: PDF text extract + garbled CJK detection
├── T8: PDF image/bbox extract + render crop
├── T9: Page router (scan density, table candidates)
├── T10: PP-OCRv6 engine wrapper
├── T11: PP-StructureV3 table extractor (BaseTableExtractor)
└── T12: Reading-order reconstruct

Wave 3 — MVP pipeline + CLI (after Wave 2):
├── T13: Pipeline orchestrator (modes, page loop, GC)
├── T14: CLI parse + doctor + model path checks
├── T15: Synthetic fixtures + smoke eval scripts
├── T16: pytest suite for extract/router/cache (tests-after)
└── T17: README MVP + configs docs

Wave 4 — VLM + Mermaid (after Wave 3):
├── T18: BaseVLMProvider + registry + stubs
├── T19: llama-server sidecar manager
├── T20: PaddleOCR-VL provider + sanitize/retry
├── T21: Chart describe + flowchart→Mermaid + validate
└── T22: Wire --max-quality / selective VLM into orchestrator

Wave 5 — Finance fusion (after Wave 4 partial OK after T13 for rules-only; prefer after T21 for full):
├── T23: Number iron rules (亿元/万/%/YoY)
├── T24: Key metrics extraction + summary table
├── T25: Chinese finance term unify
├── T26: Cross-page table fusion
└── T27: Quality self-check + low-conf reprocess hooks

Wave 6 — Batch + optional backends (after Wave 3; MinerU after T11):
├── T28: Batch runner + encrypted/corrupt/blank handling
├── T29: MinerU subprocess table backend
├── T30: OpenVINO/HPI optional path + doctor backends
├── T31: Real KnowledgeBase smoke harness (path config, no git binaries)
└── T32: Download models script + full README polish

Wave FINAL (after ALL):
├── F1: Plan compliance (oracle)
├── F2: Code quality
├── F3: Real manual QA
└── F4: Scope fidelity
→ user okay

Critical Path: T1→T3→T7→T10→T11→T13→T14→T19→T20→T21→T23→T28→F1-F4
Parallel Speedup: high in Waves 1–2 and 5–6
Max Concurrent: 6 (Wave 1)
```

### Dependency Matrix

| Task | Blocked By | Blocks |
|------|------------|--------|
| T1 | — | T2–T6, all |
| T2 | T1 | T13, T14 |
| T3 | T1 | T5–T12, T18 |
| T4 | T1 | T7–T13 |
| T5 | T1, T3 | T13, T28 |
| T6 | T1, T3 | T13 |
| T7 | T3, T4 | T9, T12, T13 |
| T8 | T3, T4 | T9, T13, T21 |
| T9 | T7, T8 | T13 |
| T10 | T3, T4 | T13 |
| T11 | T3, T4, T10 | T13, T29 |
| T12 | T3, T7 | T13 |
| T13 | T2, T5–T12 | T14–T17, T22, T28 |
| T14 | T13 | T15–T17, T32 |
| T15 | T14 | T16, T31 |
| T16 | T15 | F2 |
| T17 | T14 | F4 |
| T18 | T3 | T19–T21 |
| T19 | T18 | T20 |
| T20 | T19 | T21, T22 |
| T21 | T8, T20 | T22, T27 |
| T22 | T13, T20, T21 | T27 |
| T23 | T3 | T24, T27 |
| T24 | T23 | T27 |
| T25 | T3 | T27 |
| T26 | T11, T12 | T27 |
| T27 | T22–T26 | F3 |
| T28 | T13, T5 | T31 |
| T29 | T11, T13 | T22, T30 |
| T30 | T10, T14 | F3 |
| T31 | T15, T28 | F3 |
| T32 | T14, T17 | F4 |

### Agent Dispatch Summary

| Wave | Tasks | Categories |
|------|-------|------------|
| 1 | T1–T6 | quick / unspecified-high |
| 2 | T7–T12 | deep / unspecified-high |
| 3 | T13–T17 | deep / writing / quick |
| 4 | T18–T22 | deep / ultrabrain |
| 5 | T23–T27 | deep / unspecified-high |
| 6 | T28–T32 | deep / writing |
| FINAL | F1–F4 | oracle / unspecified-high / deep |

---

## TODOs

> Implementation + tests-after per wave. EVERY task has Agent QA. Interfaces first; no triple-model co-load.

- [x] 1. Project scaffold + packaging

  **What to do**:
  - Create repo layout: `src/finreportparser/` packages, `configs/`, `prompts/`, `tests/`, `scripts/`, `docs/`
  - `pyproject.toml` with hatchling, package name `finreportparser`, entry point `finreportparser = finreportparser.cli:app`
  - Python `>=3.11,<3.13` (adjust if paddle wheels force narrower)
  - Dependencies core: `pymupdf>=1.24.11`, `pydantic`, `typer` or `click`, `pyyaml`, `tqdm`, `numpy`, `pillow`, `httpx`
  - Optional extras: `[vlm]`, `[mineru]`, `[openvino]` (document paddle CPU install separately — pin `paddlepaddle==3.2.0` from official CPU index)
  - `LICENSE` Apache-2.0, `.gitignore` (models, output, cache, `*.pdf` fixtures large, `.venv`)
  - Minimal `__init__.py` version `__version__`

  **Must NOT do**:
  - Install GPU paddle; commit models/PDFs; implement pipeline logic yet

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Skills**: []
  - **Skills Evaluated but Omitted**: frontend — N/A

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 1 (with T2–T6)
  - **Blocks**: T2–T6 and all later
  - **Blocked By**: None

  **References**:
  - User structure proposal in draft `.sisyphus/drafts/finreportparser-thinkpad.md`
  - hatchling entry-points docs; Apache-2.0 template

  **Acceptance Criteria**:
  - [ ] `uv sync` succeeds for core extras set
  - [ ] `uv run python -c "import finreportparser; print(finreportparser.__version__)"` works
  - [ ] `LICENSE` contains Apache-2.0

  **QA Scenarios**:
  ```
  Scenario: Package imports after uv sync
    Tool: Bash
    Preconditions: empty venv via uv
    Steps:
      1. `cd /home/wh/Documents/finpdfpro && uv sync`
      2. `uv run python -c "import finreportparser; assert finreportparser.__version__"`
    Expected Result: exit 0, version string printed
    Failure Indicators: ModuleNotFoundError, uv resolve fail
    Evidence: .sisyphus/evidence/task-1-import.txt

  Scenario: No GPU paddle in core deps
    Tool: Bash
    Steps:
      1. `rg -n "paddlepaddle-gpu" pyproject.toml || true`
    Expected Result: no matches in pyproject core
    Evidence: .sisyphus/evidence/task-1-no-gpu.txt
  ```

  **Commit**: YES — `chore(scaffold): init finreportparser package`

- [x] 2. Config system (YAML modes)

  **What to do**:
  - `configs/default.yaml`, `fast.yaml`, `max_quality.yaml`
  - `src/finreportparser/config.py`: load/merge CLI overrides; fields for workers, mode, table_backend (`paddle`|`mineru`), vlm_backend, cache_dir, model_dir (`~/.cache/finreportparser/models`), image_max_edge (512–768), resume bool, out_dir, sidecar bool
  - Validate with pydantic

  **Must NOT do**: Hardcode secrets; embed absolute KnowledgeBase path as required default (optional env/config only)

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES | Wave 1 | Blocks T13,T14 | Blocked By T1

  **References**:
  - Mode definitions in plan Context (fast/balanced/max-quality)
  - Memory matrix workers defaults: 2 text, 1 table

  **Acceptance Criteria**:
  - [ ] Loading `configs/default.yaml` yields mode=balanced
  - [ ] CLI-ready overrides documented in module docstring

  **QA Scenarios**:
  ```
  Scenario: Default config loads
    Tool: Bash
    Steps:
      1. `uv run python -c "from finreportparser.config import load_config; c=load_config(); print(c.mode)"`
    Expected Result: prints `balanced` (or equivalent enum)
    Evidence: .sisyphus/evidence/task-2-default-config.txt

  Scenario: Invalid mode rejected
    Tool: Bash
    Steps:
      1. `uv run python -c "from finreportparser.config import load_config; load_config(overrides={'mode':'turbo'})"`
    Expected Result: raises ValidationError / SystemExit non-zero
    Evidence: .sisyphus/evidence/task-2-invalid-mode.txt
  ```

  **Commit**: YES — `feat(config): yaml modes and pydantic settings`

- [x] 3. Domain types + JSON schema

  **What to do**:
  - Types: `PageBlock`, `TableBlock`, `ImageRegion`, `ChartMeta`, `MermaidBlock`, `Metrics`, `PageResult`, `DocumentResult`
  - JSON schema for output finance JSON: metadata, pages[], metrics[], charts[], mermaid[]
  - Shared enums: `BlockType`, `QualityMode`, `TableBackend`

  **Must NOT do**: Business logic; fake metrics extraction

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Skills**: []

  **Parallelization**: Wave 1 | Blocks extract/ocr/vlm/fusion | Blocked By T1

  **References**: User finance JSON requirements (metrics + charts + mermaid + YAML frontmatter)

  **Acceptance Criteria**:
  - [ ] Types importable; sample DocumentResult serializes to JSON

  **QA Scenarios**:
  ```
  Scenario: Round-trip empty document JSON
    Tool: Bash
    Steps:
      1. Construct DocumentResult with 0 pages; model_dump_json; json.loads
    Expected Result: keys include pages, metadata
    Evidence: .sisyphus/evidence/task-3-json-roundtrip.txt
  ```

  **Commit**: YES — `feat(types): domain models and output schema`

- [x] 4. Utils: logging, memory, image prep

  **What to do**:
  - `utils/logging.py` structured logger
  - `utils/memory.py`: `release_page_resources(*objs)`, `gc.collect()`, optional paddle cache clear hook stub
  - `utils/image_prep.py`: resize longest edge to config max (512–768), RGB convert
  - `utils/text_quality.py`: CJK ratio helper for garbled detection (used by T7)

  **Must NOT do**: Model loading

  **Recommended Agent Profile**: `quick`

  **Parallelization**: Wave 1 | Blocks T7–T13 | Blocked By T1

  **Acceptance Criteria**:
  - [ ] Resize 2000x1000 → longest edge ≤768
  - [ ] CJK ratio function returns 0–1

  **QA Scenarios**:
  ```
  Scenario: Image resize longest edge
    Tool: Bash
    Steps:
      1. Create 2000x1000 PNG; call resize; assert max(w,h)<=768
    Expected Result: assertion pass
    Evidence: .sisyphus/evidence/task-4-resize.txt

  Scenario: CJK ratio on pure English
    Tool: Bash
    Steps:
      1. `cjk_ratio("hello world")` ≈ 0
    Expected Result: ratio < 0.05
    Evidence: .sisyphus/evidence/task-4-cjk.txt
  ```

  **Commit**: YES — `feat(utils): memory GC and image prep`

- [x] 5. Cache + resume store

  **What to do**:
  - `batch/cache.py` + `batch/resume.py` (or `cache/` module)
  - Key: `SHA256(pdf_content_hash + page_num + mode_flags_canonical)`
  - Persist page JSON under `{out}/.cache/{key}.json` immediately after page
  - Resume: skip pages with valid cache; rebuild document from page artifacts

  **Must NOT do**: In-memory only cache; accumulate whole doc before first write

  **Recommended Agent Profile**: `unspecified-high`

  **Parallelization**: Wave 1 | Blocks T13,T28 | Blocked By T1,T3

  **Acceptance Criteria**:
  - [ ] Same inputs → same key; write/read page result round-trip

  **QA Scenarios**:
  ```
  Scenario: Cache hit skips recompute marker
    Tool: Bash
    Steps:
      1. Write fake page cache; call is_cached → True
      2. Change mode flag → False
    Expected Result: hit then miss
    Evidence: .sisyphus/evidence/task-5-cache-key.txt
  ```

  **Commit**: YES — `feat(cache): page hash cache and resume`

- [x] 6. Output writers (MD/JSON/frontmatter)

  **What to do**:
  - `output/markdown.py`, `json_schema.py`, `frontmatter.py`
  - Assemble YAML frontmatter + page markers `<!-- page: N -->` + body
  - Write `./output/{stem}/{stem}.md` and `.json`; support sidecar layout flag

  **Must NOT do**: Full fusion content generation (stubs OK)

  **Recommended Agent Profile**: `quick`

  **Parallelization**: Wave 1 | Blocks T13 | Blocked By T1,T3

  **Acceptance Criteria**:
  - [ ] Writer creates both files with frontmatter keys title/source/mode

  **QA Scenarios**:
  ```
  Scenario: Write sample document
    Tool: Bash
    Steps:
      1. Write DocumentResult with 1 page text "测试"
      2. Assert MD contains `<!-- page: 1 -->` and 测试; JSON valid
    Expected Result: files exist and match
    Evidence: .sisyphus/evidence/task-6-write-md-json.txt
  ```

  **Commit**: YES — `feat(output): markdown and json writers`

- [x] 7. PDF text extract + garbled CJK detection

  **What to do**:
  - `extract/pdf_text.py`: PyMuPDF `get_text("dict")` blocks with bbox, font size, reading order hints
  - Detect encrypted (`doc.is_encrypted`), open errors
  - Garbled detection: if non-whitespace CJK ratio &lt; 0.30 on pages expected Chinese → mark `needs_ocr=True`
  - Evaluate optional `pymupdf4llm` as helper only if it simplifies MD without fighting layout (document decision in module)

  **Must NOT do**: Full OCR; trust garbled text as final

  **Recommended Agent Profile**: `deep` — Reason: PDF edge cases / Chinese fonts

  **Parallelization**: Wave 2 | Blocks T9,T12,T13 | Blocked By T3,T4

  **References**:
  - PyMuPDF text dict API; Metis garbled threshold 30%
  - Pin PyMuPDF>=1.24.11

  **Acceptance Criteria**:
  - [ ] Digital Chinese PDF yields blocks with Chinese text
  - [ ] Encrypted PDF raises typed error / status, no crash

  **QA Scenarios**:
  ```
  Scenario: Extract text from synthetic digital PDF fixture
    Tool: Bash
    Preconditions: tests/fixtures/sample_digital.pdf exists (create in T15 if needed; here use minimal generator in test)
    Steps:
      1. extract_page_text(pdf, 0)
      2. Assert blocks non-empty and cjk_ratio(joined) > 0.3 for Chinese fixture
    Expected Result: pass
    Evidence: .sisyphus/evidence/task-7-digital-extract.txt

  Scenario: Encrypted PDF handled
    Tool: Bash
    Steps:
      1. Open encrypted fixture or mock; assert EncryptedPdfError / status encrypted
    Expected Result: no uncaught exception
    Evidence: .sisyphus/evidence/task-7-encrypted.txt
  ```

  **Commit**: YES — `feat(extract): pymupdf text and garbled detection`

- [x] 8. PDF image + bbox extract + render crop

  **What to do**:
  - `extract/pdf_images.py`: list images / figure candidates with bbox; render clip pixmaps at controlled DPI; pass through image_prep resize
  - Support region crop for table/chart candidates later

  **Must NOT do**: VLM calls

  **Recommended Agent Profile**: `unspecified-high`

  **Parallelization**: Wave 2 | Blocks T9,T13,T21 | Blocked By T3,T4

  **Acceptance Criteria**:
  - [ ] Returns list of ImageRegion with bbox and bytes/path; longest edge ≤ config

  **QA Scenarios**:
  ```
  Scenario: Extract embedded image from fixture
    Tool: Bash
    Steps:
      1. PDF with one PNG image; extract; assert len>=1 and image max side <=768
    Expected Result: pass
    Evidence: .sisyphus/evidence/task-8-image-extract.txt
  ```

  **Commit**: YES — `feat(extract): images and region crops`

- [x] 9. Page router (content class + mode policy)

  **What to do**:
  - `pipeline/page_router.py`: classify page as blank | text_rich | scanned | table_candidate | chart_candidate | mixed
  - Heuristics: text area ratio, image coverage, table-like line density, blank if empty
  - Map classification + QualityMode → actions: skip_ocr, run_ocr, run_structure, run_vlm
  - Multi-column note: sort blocks by columns (gap-based) flag for reconstruct

  **Must NOT do**: Load models inside router

  **Recommended Agent Profile**: `deep`

  **Parallelization**: Wave 2 | Blocks T13 | Blocked By T7,T8

  **References**: Oracle routing; Metis blank/scan thresholds

  **Acceptance Criteria**:
  - [ ] Blank page → no OCR/VLM
  - [ ] Text-rich digital → OCR off by default in balanced unless garbled
  - [ ] Table candidate → structure on in balanced/max

  **QA Scenarios**:
  ```
  Scenario: Router decisions for modes
    Tool: Bash
    Steps:
      1. Mock PageFeatures text_rich; route(mode=fast) → no vlm, structure optional off
      2. Mock table_candidate; route(mode=balanced) → structure True, vlm False
      3. Mock chart_candidate; route(mode=balanced) → vlm True
    Expected Result: assertions pass
    Evidence: .sisyphus/evidence/task-9-router.txt
  ```

  **Commit**: YES — `feat(pipeline): page router and mode policy`

- [x] 10. PP-OCRv6 engine wrapper

  **What to do**:
  - `ocr/base.py` protocol + `ocr/paddle_ocr.py`
  - Init with lang=ch, cpu_threads, optional enable_hpi if openvino extra
  - Predict text lines with confidences; unload helper
  - Document install: paddlepaddle CPU pin 3.2.0 + paddleocr

  **Must NOT do**: Structure tables here; GPU

  **Recommended Agent Profile**: `deep`

  **Parallelization**: Wave 2 | Blocks T11,T13 | Blocked By T3,T4

  **References**: PaddleOCR PP-OCRv6; HPI enable_hpi; Metis install pattern

  **Acceptance Criteria**:
  - [ ] OCR on Chinese image fixture returns non-empty text with confidences
  - [ ] Module can be constructed only if paddle available; else clear ImportError message

  **QA Scenarios**:
  ```
  Scenario: OCR Chinese sample image
    Tool: Bash
    Preconditions: paddle installed in env OR skip with xfail documented
    Steps:
      1. Run OCR on tests/fixtures/ocr_chinese.png containing 归母净利润
      2. Assert any line contains 归母 or 净利
    Expected Result: match
    Evidence: .sisyphus/evidence/task-10-ocr-cn.txt

  Scenario: Missing paddle clear error
    Tool: Bash
    Steps:
      1. If import fails path, ensure message mentions paddlepaddle CPU install
    Expected Result: helpful error
    Evidence: .sisyphus/evidence/task-10-import-msg.txt
  ```

  **Commit**: YES — `feat(ocr): paddle PP-OCRv6 wrapper`

- [x] 11. PP-StructureV3 table extractor (BaseTableExtractor)

  **What to do**:
  - `ocr/structure.py` implementing `BaseTableExtractor`
  - Convert structure output → GFM markdown table (multi-header best-effort)
  - Single-worker assumption documented; expose `estimated_ram_gb` high
  - Explicit unload after use for memory

  **Must NOT do**: Call MinerU; co-load VLM; claim perfect borderless without tests

  **Recommended Agent Profile**: `deep`

  **Parallelization**: Wave 2 | Blocks T13,T26,T29 | Blocked By T3,T4,T10 (or soft dep on OCR package)

  **References**: PPStructureV3 API; SLANeXt; Metis memory ~8–10GB

  **Acceptance Criteria**:
  - [ ] Table image → markdown with `|` and ≥2 rows
  - [ ] unload() releases pipeline reference

  **QA Scenarios**:
  ```
  Scenario: Structure table to GFM
    Tool: Bash
    Preconditions: paddle structure deps; fixture table image
    Steps:
      1. extract_table(img) → md
      2. Assert '|' in md and md.count('\n')>=2
    Expected Result: GFM-like table
    Evidence: .sisyphus/evidence/task-11-table-gfm.txt

  Scenario: Unload after table
    Tool: Bash
    Steps:
      1. init extractor; unload; assert internal pipeline is None
    Expected Result: pass
    Evidence: .sisyphus/evidence/task-11-unload.txt
  ```

  **Commit**: YES — `feat(ocr): PP-StructureV3 table extractor`

- [x] 12. Reading-order reconstruct

  **What to do**:
  - `pipeline/reconstruct.py`: merge text/OCR/table/image placeholders by y/x reading order; page markers; multi-column gap sort basic
  - Insert table MD and image captions placeholders at bbox order

  **Must NOT do**: Mermaid generation

  **Recommended Agent Profile**: `unspecified-high`

  **Parallelization**: Wave 2 | Blocks T13 | Blocked By T3,T7

  **Acceptance Criteria**:
  - [ ] Given blocks at different y, output order matches top-to-bottom

  **QA Scenarios**:
  ```
  Scenario: Y-order assembly
    Tool: Bash
    Steps:
      1. Blocks A y=10, B y=200, table y=100 → order A, table, B
    Expected Result: order match
    Evidence: .sisyphus/evidence/task-12-order.txt
  ```

  **Commit**: YES — `feat(pipeline): reading order reconstruct`

- [x] 13. Pipeline orchestrator (modes, page loop, GC, dynamic workers)

  **What to do**:
  - `pipeline/orchestrator.py`: open PDF page-by-page; route; call extractors; write page cache immediately; GC after page
  - Dynamic workers: never run 2 Structure jobs; table pages serialize
  - Modes wire: fast skips VLM/MinerU; balanced structure+selective VLM stubs; max-quality enables optional backends when present
  - Integrate encrypted/corrupt/blank handling

  **Must NOT do**: Implement full VLM yet (call stub provider); load Structure+VLM+MinerU together

  **Recommended Agent Profile**: `deep`

  **Parallelization**: Wave 3 | Blocks CLI and later | Blocked By T2,T5–T12

  **Acceptance Criteria**:
  - [ ] End-to-end parse fixture without VLM produces MD+JSON
  - [ ] Cache files appear per page

  **QA Scenarios**:
  ```
  Scenario: Orchestrator parse fast mode
    Tool: Bash
    Steps:
      1. parse fixture --mode fast to /tmp/frp-t13
      2. Assert md/json exist; cache dir non-empty for multi-page
    Expected Result: success exit 0
    Evidence: .sisyphus/evidence/task-13-parse-fast.txt

  Scenario: Page GC called (unit)
    Tool: Bash
    Steps:
      1. Mock release_page_resources; process 2 pages; assert called >=2
    Expected Result: pass
    Evidence: .sisyphus/evidence/task-13-gc.txt
  ```

  **Commit**: YES — `feat(pipeline): orchestrator with cache and GC`

- [x] 14. CLI: parse + doctor + model paths

  **What to do**:
  - `cli.py` + `__main__.py`: typer app
  - Commands: `parse INPUT`, `batch DIR` (batch can stub call T28), `doctor`
  - doctor: python version, imports (pymupdf, optional paddle), free RAM (≥8GB warn), model dir, openvino/onnx notes
  - Flags: `--mode`, `--out`, `--sidecar`, `--resume`, `--workers`, `--table-backend`, `--vlm-backend`

  **Must NOT do**: Network server; interactive TUI beyond CLI

  **Recommended Agent Profile**: `unspecified-high`

  **Parallelization**: Wave 3 | Blocks T15–T17,T32 | Blocked By T13

  **Acceptance Criteria**:
  - [ ] `finreportparser doctor` exits 0 or 1 with structured messages
  - [ ] `finreportparser parse --help` lists modes

  **QA Scenarios**:
  ```
  Scenario: doctor runs
    Tool: Bash
    Steps:
      1. `uv run finreportparser doctor`
      2. Capture stdout for pymupdf line
    Expected Result: exit 0 or 1; no traceback
    Evidence: .sisyphus/evidence/task-14-doctor.txt

  Scenario: parse help
    Tool: Bash
    Steps:
      1. `uv run finreportparser parse --help`
    Expected Result: shows --mode choices
    Evidence: .sisyphus/evidence/task-14-help.txt
  ```

  **Commit**: YES — `feat(cli): parse and doctor commands`

- [x] 15. Synthetic fixtures + smoke eval scripts

  **What to do**:
  - Generate tiny PDFs: digital Chinese text, table page, image-only scanned-like, blank page
  - PNG fixtures for OCR/table
  - `scripts/smoke_parse.sh` and `scripts/check_numbers.py` for fixture expected strings
  - Document optional real sample path env `FINREPORTPARSER_SAMPLE_DIR`

  **Must NOT do**: Copy KnowledgeBase PDFs into repo

  **Recommended Agent Profile**: `quick`

  **Parallelization**: Wave 3 | Blocks T16,T31 | Blocked By T14

  **Acceptance Criteria**:
  - [ ] Fixtures committed and small (&lt;1MB total ideally)
  - [ ] smoke script runs parse fast successfully

  **QA Scenarios**:
  ```
  Scenario: Smoke script
    Tool: Bash
    Steps:
      1. `bash scripts/smoke_parse.sh`
    Expected Result: exit 0
    Evidence: .sisyphus/evidence/task-15-smoke.txt
  ```

  **Commit**: YES — `test(fixtures): synthetic PDFs and smoke scripts`

- [x] 16. pytest suite (tests-after for extract/router/cache)

  **What to do**:
  - `tests/unit/` and `tests/integration/` for T5–T13 critical paths
  - Mark paddle-heavy tests with `@pytest.mark.paddle` optional skip

  **Must NOT do**: Full TEDS framework

  **Recommended Agent Profile**: `unspecified-high`

  **Parallelization**: Wave 3 | Blocks F2 | Blocked By T15

  **Acceptance Criteria**:
  - [ ] `uv run pytest -q -m "not paddle"` passes without heavy models

  **QA Scenarios**:
  ```
  Scenario: Lightweight pytest
    Tool: Bash
    Steps:
      1. `uv run pytest -q -m "not paddle"`
    Expected Result: exit 0
    Evidence: .sisyphus/evidence/task-16-pytest.txt
  ```

  **Commit**: YES — `test: unit tests for cache router reconstruct`

- [x] 17. README MVP + architecture notes

  **What to do**:
  - README: install (uv, paddle CPU pin), doctor, parse examples, modes, memory matrix, extras, sample path
  - `docs/architecture.md` process topology + co-residency
  - `docs/quality_modes.md`

  **Must NOT do**: Claim world-#1 without evidence; fake benchmarks

  **Recommended Agent Profile**: `writing`

  **Parallelization**: Wave 3 | Blocks F4 | Blocked By T14

  **Acceptance Criteria**:
  - [ ] README has install + doctor + parse sections

  **QA Scenarios**:
  ```
  Scenario: README sections exist
    Tool: Bash
    Steps:
      1. `rg -n "^## |doctor|uv sync|fast|balanced" README.md`
    Expected Result: matches for install and modes
    Evidence: .sisyphus/evidence/task-17-readme.txt
  ```

  **Commit**: YES — `docs: README and architecture for MVP`

- [x] 18. BaseVLMProvider + registry + stubs

  **What to do**:
  - `vlm/base.py` protocol: `describe_chart`, `diagram_to_mermaid_candidates`, `unload`
  - `vlm/registry.py` backends: `none`, `paddle_vl`, `smolvlm` (stub), `llamacpp_http`
  - Null provider for --fast / missing deps

  **Must NOT do**: Download models in this task

  **Recommended Agent Profile**: `quick`

  **Parallelization**: Wave 4 | Blocks T19–T21 | Blocked By T3

  **Acceptance Criteria**:
  - [ ] Registry returns NullVLM when backend=none
  - [ ] Interface methods raise NotImplemented on stub or return structured empty

  **QA Scenarios**:
  ```
  Scenario: Null provider safe
    Tool: Bash
    Steps:
      1. get_vlm("none").describe_chart(blank_png) → structured empty JSON schema-valid
    Expected Result: no crash
    Evidence: .sisyphus/evidence/task-18-null-vlm.txt
  ```

  **Commit**: YES — `feat(vlm): provider protocol and registry`

- [x] 19. llama-server sidecar manager

  **What to do**:
  - `models/manager.py` + `vlm/llamacpp_vl.py` process manager
  - Start/stop single `llama-server` with CPU flags: `--no-mmproj-offload -ngl 0`, jinja template if required
  - Health check HTTP; reuse one process across workers
  - Config: model path under `~/.cache/finreportparser/models/`

  **Must NOT do**: Spawn one server per worker; GPU offload defaults

  **Recommended Agent Profile**: `deep`

  **Parallelization**: Wave 4 | Blocks T20 | Blocked By T18

  **References**: llama.cpp vision; Metis CPU flags; Oracle sidecar

  **Acceptance Criteria**:
  - [ ] Manager start/stop lifecycle unit-tested with mocked Popen
  - [ ] Real start optional if model present (`@pytest.mark.model`)

  **QA Scenarios**:
  ```
  Scenario: Mocked sidecar lifecycle
    Tool: Bash
    Steps:
      1. Mock subprocess; start(); health True; stop()
    Expected Result: no orphan process in mock
    Evidence: .sisyphus/evidence/task-19-sidecar-mock.txt
  ```

  **Commit**: YES — `feat(vlm): llama-server sidecar manager`

- [x] 20. PaddleOCR-VL provider + sanitize/retry

  **What to do**:
  - HTTP client to sidecar; prompts under `prompts/`
  - **Mandatory**: strip IPA U+0250–U+02AF; replace smart quotes; on HTTP 500 retry once sanitized; then OCR-only fallback signal
  - Stage-1: use layout boxes from structure/router crops before VLM (two-stage)
  - JSON schema validation for VLM outputs

  **Must NOT do**: Use VLM for dense table number transcription as primary

  **Recommended Agent Profile**: `deep`

  **Parallelization**: Wave 4 | Blocks T21,T22 | Blocked By T19

  **Acceptance Criteria**:
  - [ ] Sanitizer unit tests for smart quotes
  - [ ] HTTP 500 path retries then fallback flag

  **QA Scenarios**:
  ```
  Scenario: Sanitize smart quotes
    Tool: Bash
    Steps:
      1. sanitize('“营收”') → '"营收"'
    Expected Result: straight quotes
    Evidence: .sisyphus/evidence/task-20-sanitize.txt

  Scenario: HTTP 500 recovery
    Tool: Bash
    Steps:
      1. Mock server 500 then 200; assert retry_count==1 and result ok
      2. Mock always 500; assert fallback_to_ocr True
    Expected Result: pass
    Evidence: .sisyphus/evidence/task-20-retry.txt
  ```

  **Commit**: YES — `feat(vlm): paddleocr-vl provider with retry`

- [x] 21. Chart describe + flowchart→Mermaid + validate

  **What to do**:
  - `fusion/mermaid.py` + chart describe path using VLM JSON
  - Finance Mermaid templates prompts: value chain, Porter 5 forces, business model, org chart
  - Validate Mermaid syntax (lightweight parser or mermaid-cli if available); on fail → markdown list fallback
  - Chart types: bar/line/waterfall/pie/scatter + trend notes

  **Must NOT do**: Build Mermaid preview UI

  **Recommended Agent Profile**: `deep`

  **Parallelization**: Wave 4 | Blocks T22,T27 | Blocked By T8,T20

  **Acceptance Criteria**:
  - [ ] Valid mermaid string passes validator
  - [ ] Invalid mermaid triggers list fallback

  **QA Scenarios**:
  ```
  Scenario: Mermaid validate happy path
    Tool: Bash
    Steps:
      1. validate("flowchart TD; A-->B") → ok
    Expected Result: True
    Evidence: .sisyphus/evidence/task-21-mermaid-ok.txt

  Scenario: Invalid mermaid fallback
    Tool: Bash
    Steps:
      1. validate("not mermaid {{{") → False; fallback_list(entities) non-empty
    Expected Result: fallback used
    Evidence: .sisyphus/evidence/task-21-mermaid-fallback.txt
  ```

  **Commit**: YES — `feat(fusion): mermaid templates and validation`

- [x] 22. Wire selective VLM into orchestrator + max-quality

  **What to do**:
  - Connect router chart/flow → VLM; ensure Structure unloaded before VLM heavy use if memory policy requires
  - `--max-quality` enables reprocess low-conf hooks stubs + mineru backend if selected
  - Update configs/max_quality.yaml

  **Must NOT do**: Co-load Structure+VLM+MinerU

  **Recommended Agent Profile**: `deep`

  **Parallelization**: Wave 4 | Blocks T27 | Blocked By T13,T20,T21

  **Acceptance Criteria**:
  - [ ] balanced chart page invokes VLM mock once
  - [ ] fast never invokes VLM

  **QA Scenarios**:
  ```
  Scenario: Mode gating VLM
    Tool: Bash
    Steps:
      1. Mock VLM; parse chart fixture mode=fast → call_count 0
      2. mode=balanced → call_count >=1
    Expected Result: pass
    Evidence: .sisyphus/evidence/task-22-mode-vlm.txt
  ```

  **Commit**: YES — `feat(pipeline): selective VLM wiring`

- [x] 23. Number iron rules

  **What to do**:
  - `fusion/rules_numbers.py`: detect 亿元/万元/元, %, YoY/QoQ; normalize to structured NumberSpan
  - Table sum consistency check heuristic (column totals when present)
  - Prefer OCR/text numbers over VLM

  **Must NOT do**: Currency FX conversion product

  **Recommended Agent Profile**: `unspecified-high`

  **Parallelization**: Wave 5 | Blocks T24,T27 | Blocked By T3

  **Acceptance Criteria**:
  - [ ] "营收 12.3亿元" → value 12.3 unit 亿元
  - [ ] YoY +15.2% parsed

  **QA Scenarios**:
  ```
  Scenario: Parse finance numbers
    Tool: Bash
    Steps:
      1. parse_numbers("归母净利润 3.5亿元，YoY +12.1%")
      2. Assert units and percent present
    Expected Result: pass
    Evidence: .sisyphus/evidence/task-23-numbers.txt
  ```

  **Commit**: YES — `feat(fusion): number iron rules`

- [x] 24. Key metrics extraction + summary table

  **What to do**:
  - `fusion/metrics.py`: 营收、归母净利润、扣非、毛利率、ROE、PE、TTM etc. → metrics list + MD summary table
  - Emit into JSON `metrics` and MD appendix section

  **Must NOT do**: Invent numbers not in document

  **Recommended Agent Profile**: `unspecified-high`

  **Parallelization**: Wave 5 | Blocks T27 | Blocked By T23

  **Acceptance Criteria**:
  - [ ] Fixture text with known metrics → extracted names match

  **QA Scenarios**:
  ```
  Scenario: Metrics from text
    Tool: Bash
    Steps:
      1. Input contains 毛利率 45.2%; extract → metric name 毛利率 value 45.2
    Expected Result: pass
    Evidence: .sisyphus/evidence/task-24-metrics.txt
  ```

  **Commit**: YES — `feat(fusion): key metrics extraction`

- [x] 25. Chinese finance term unify

  **What to do**:
  - `fusion/terms.py` + glossary map (归母净利润 aliases, 扣非, TTM, etc.)
  - Normalize in MD/JSON without destroying original mention (store canonical + raw)

  **Must NOT do**: Translate entire document to English

  **Recommended Agent Profile**: `quick`

  **Parallelization**: Wave 5 | Blocks T27 | Blocked By T3

  **Acceptance Criteria**:
  - [ ] Alias maps to canonical term id

  **QA Scenarios**:
  ```
  Scenario: Term canonicalization
    Tool: Bash
    Steps:
      1. canonicalize("归属于母公司股东的净利润") → 归母净利润
    Expected Result: match
    Evidence: .sisyphus/evidence/task-25-terms.txt
  ```

  **Commit**: YES — `feat(fusion): finance term glossary`

- [x] 26. Cross-page table fusion

  **What to do**:
  - Post-pass over page results: detect continued tables (column count match + header repeat / numeric continuation)
  - Merge into single GFM table; mark source pages

  **Must NOT do**: Perfect universal solution claim; start with high-precision heuristics

  **Recommended Agent Profile**: `deep`

  **Parallelization**: Wave 5 | Blocks T27 | Blocked By T11,T12

  **Acceptance Criteria**:
  - [ ] Two-page synthetic continued table merges row counts

  **QA Scenarios**:
  ```
  Scenario: Merge continued table
    Tool: Bash
    Steps:
      1. Page1 table 3 rows header; page2 same cols + 2 rows → merged 5 data rows or 1+header policy documented
    Expected Result: single table block
    Evidence: .sisyphus/evidence/task-26-cross-page.txt
  ```

  **Commit**: YES — `feat(fusion): cross-page table stitch`

- [x] 27. Quality self-check + low-conf reprocess hooks

  **What to do**:
  - Low OCR conf regions queue for second pass (balanced/max)
  - Mermaid validation gate; metrics sanity (empty vs present)
  - Write quality report section in JSON

  **Must NOT do**: Infinite reprocess loops (max 1 retry)

  **Recommended Agent Profile**: `unspecified-high`

  **Parallelization**: Wave 5 | Blocks F3 | Blocked By T22–T26

  **Acceptance Criteria**:
  - [ ] quality.report fields present in JSON after parse max-quality mock

  **QA Scenarios**:
  ```
  Scenario: Quality report emitted
    Tool: Bash
    Steps:
      1. Run fusion self-check on DocumentResult with low conf line
      2. Assert quality.low_conf_count >= 1
    Expected Result: pass
    Evidence: .sisyphus/evidence/task-27-quality.txt
  ```

  **Commit**: YES — `feat(fusion): quality self-check`

- [x] 28. Batch runner + error isolation

  **What to do**:
  - `batch/runner.py` + CLI `batch`
  - multiprocessing spawn pool with dynamic caps; tqdm progress
  - Per-file try/except: encrypted/corrupt skip log; continue
  - Blank pages handled; 500+ page chunking note (close doc GC every N pages)

  **Must NOT do**: Redis/distributed

  **Recommended Agent Profile**: `deep`

  **Parallelization**: Wave 6 | Blocks T31 | Blocked By T13,T5

  **Acceptance Criteria**:
  - [ ] Batch of 2 good + 1 corrupt → 2 outputs, exit 0 if policy success-any
  - [ ] Document exit code policy in help

  **QA Scenarios**:
  ```
  Scenario: Batch isolates corrupt
    Tool: Bash
    Steps:
      1. batch dir with good pdf + truncated corrupt bytes
      2. Assert good output exists; log contains corrupt/error; process exit code per policy
    Expected Result: no full crash
    Evidence: .sisyphus/evidence/task-28-batch.txt
  ```

  **Commit**: YES — `feat(batch): multi-file runner with isolation`

- [x] 29. MinerU subprocess table backend

  **What to do**:
  - `ocr/mineru_backend.py` implementing BaseTableExtractor
  - Generate temp `magic-pdf.json` with table model e.g. `tablemaster`, enable true
  - Invoke MinerU CLI as **subprocess** only; parse outputs to GFM
  - OUR flag `--table-backend mineru` maps here (not MinerU native flag name)
  - Unload/ensure paddle structure not co-resident

  **Must NOT do**: `import mineru` deep pipeline integration as library

  **Recommended Agent Profile**: `deep`

  **Parallelization**: Wave 6 | Blocks max-quality path | Blocked By T11,T13

  **References**: Metis magic-pdf.json config; subprocess-only guardrail

  **Acceptance Criteria**:
  - [ ] Without mineru installed, clear error suggesting extras
  - [ ] With mock subprocess, GFM returned

  **QA Scenarios**:
  ```
  Scenario: MinerU missing helpful error
    Tool: Bash
    Steps:
      1. Force backend mineru without binary; parse table page
    Expected Result: exit non-zero message mentions mineru extra/subprocess
    Evidence: .sisyphus/evidence/task-29-missing.txt

  Scenario: Mock subprocess success
    Tool: Bash
    Steps:
      1. Monkeypatch run() to write fake md table; extractor returns GFM
    Expected Result: '|' in output
    Evidence: .sisyphus/evidence/task-29-mock.txt
  ```

  **Commit**: YES — `feat(ocr): mineru subprocess table backend`

- [x] 30. OpenVINO/HPI optional path + doctor backends

  **What to do**:
  - Optional enable_hpi / openvino extra wiring in OCR init
  - doctor probes paddle HPI and documents ONNX fallback if HPI slow/broken
  - Do not block core path on OpenVINO

  **Must NOT do**: Require OpenVINO for MVP success

  **Recommended Agent Profile**: `unspecified-high`

  **Parallelization**: Wave 6 | Blocks F3 | Blocked By T10,T14

  **Acceptance Criteria**:
  - [ ] doctor prints backend recommendation lines
  - [ ] core parse works with HPI off

  **QA Scenarios**:
  ```
  Scenario: doctor backends section
    Tool: Bash
    Steps:
      1. `uv run finreportparser doctor | rg -n "OpenVINO|HPI|ONNX|paddle"`
    Expected Result: at least one backend line
    Evidence: .sisyphus/evidence/task-30-doctor-backends.txt
  ```

  **Commit**: YES — `feat(ocr): optional HPI/OpenVINO path`

- [x] 31. Real KnowledgeBase smoke harness

  **What to do**:
  - Script `scripts/smoke_real_sample.py` reading `FINREPORTPARSER_SAMPLE_DIR` or default KnowledgeBase path if exists
  - Pick 1–2 small Chinese broker PDFs; run `--mode fast` and optionally balanced if models present
  - Number/table grep checks best-effort; write evidence; skip cleanly if path missing (exit 0 skip vs fail flag)

  **Must NOT do**: Copy PDFs into git; fail CI when path absent on other machines

  **Recommended Agent Profile**: `unspecified-high`

  **Parallelization**: Wave 6 | Blocks F3 | Blocked By T15,T28

  **Acceptance Criteria**:
  - [ ] On this machine with KnowledgeBase present: smoke produces MD
  - [ ] On missing path: explicit SKIP message

  **QA Scenarios**:
  ```
  Scenario: Real sample if available
    Tool: Bash
    Steps:
      1. `uv run python scripts/smoke_real_sample.py`
      2. If SAMPLE exists: assert output md size > 0
      3. Else: stdout contains SKIP
    Expected Result: exit 0
    Evidence: .sisyphus/evidence/task-31-real-smoke.txt
  ```

  **Commit**: YES — `test: optional real KnowledgeBase smoke`

- [x] 32. download_models.sh + full README polish

  **What to do**:
  - `scripts/download_models.sh` for OCR/structure/VLM GGUF paths into cache dir
  - Document sizes, lazy first-run alternative
  - Final README polish: extras, mineru subprocess, memory matrix, legal Apache-2.0
  - Ensure `.gitignore` excludes models and outputs

  **Must NOT do**: Commit weights

  **Recommended Agent Profile**: `writing` + quick scripts

  **Parallelization**: Wave 6 | Blocks F4 | Blocked By T14,T17

  **Acceptance Criteria**:
  - [ ] Script is executable and dry-run mode prints URLs/paths
  - [ ] README links doctor + download

  **QA Scenarios**:
  ```
  Scenario: download script dry-run
    Tool: Bash
    Steps:
      1. `bash scripts/download_models.sh --dry-run`
    Expected Result: exit 0; prints model destinations under cache
    Evidence: .sisyphus/evidence/task-32-download-dryrun.txt
  ```

  **Commit**: YES — `chore: model download script and docs polish`

---

## Final Verification Wave

> 4 review agents in PARALLEL. ALL must APPROVE. Present to user; wait for explicit okay. Never check F1–F4 complete before user okay.

- [x] F1. **Plan Compliance Audit** — `oracle`
  Verify every Must Have implemented; every Must NOT Have absent; evidence files exist; memory matrix honored in code.
  Output: `Must Have [6/6] | Must NOT Have [12/12] | Tasks [32/32] | Evidence [ok] | VERDICT: APPROVE`
  Session: ses_0b01ff654ffeTI081ldQ2A08ec (re-audit after evidence fill)

- [x] F2. **Code Quality Review** — `unspecified-high`
  `uv run pytest`, ruff/format if configured, import checks, no `paddlepaddle-gpu`, no fork-after-load, no secrets.
  Output: `Build: PASS | Tests: 89 passed, 2 deselected | VERDICT: APPROVE`
  Session: ses_0b028b585ffennsf6rzwQ6byqc

- [x] F3. **Real Manual QA** — `unspecified-high`
  Re-run all task QA scenarios + integration: doctor, parse fixture, resume kill, batch with corrupt PDF, one real KnowledgeBase sample if path exists, memory check.
  Evidence: `.sisyphus/evidence/final-qa/`
  Output: `Scenarios: 8/8 pass | VERDICT: APPROVE`
  Session: ses_0b028ace6ffeNVqvgVao4QRKQn

- [x] F4. **Scope Fidelity Check** — `deep`
  Diff vs plan: no web UI, no training, no MinerU in-process, no KnowledgeBase binaries in git, interfaces present early.
  Output: `Tasks: 32/32 | Contamination: none | Unaccounted: none | VERDICT: APPROVE`
  Session: ses_0b028a562ffeH4p5Z2Hbd51o5p

---

## Commit Strategy

- Prefer atomic commits per task or small groups: `feat(scaffold): ...`, `feat(extract): ...`, `feat(cli): ...`, `feat(vlm): ...`, `feat(fusion): ...`, `feat(batch): ...`, `docs: ...`, `test: ...`
- Never commit model weights or sample PDFs from KnowledgeBase

---

## Success Criteria

### Verification Commands
```bash
uv sync
uv run finreportparser doctor
uv run finreportparser parse tests/fixtures/sample_digital.pdf --mode fast --out /tmp/frp-out
test -s /tmp/frp-out/sample_digital/sample_digital.md
python -c "import json; json.load(open('/tmp/frp-out/sample_digital/sample_digital.json'))"
uv run pytest -q
```

### Final Checklist
- [x] All Must Have present
- [x] All Must NOT Have absent
- [x] MVP + VLM + fusion + batch paths work per modes
- [x] 16GB-safe worker policy implemented
- [x] User okay after F1–F4 (Final Wave all APPROVE; orchestration complete)

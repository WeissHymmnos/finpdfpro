# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed (content preservation)

- Text-layer table bboxes now cover only the emitted GFM rows. A prose paragraph above a table is no longer counted as a table row, so `reconcile_text_with_bboxes` cannot drop it. `sample_digital.pdf` keeps `同比增长 15.2%` → smoke gate green again. Chinese prose rows with multiple full-width commas + `。` are also rejected before region clustering.
- Fail-closed scan merge: when OCR is a stub, the embedded text layer is kept and unique OCR lines are appended, instead of replacing real text with a short OCR fragment.
- Formula promotion slices multi-line block bboxes per span, so extracted formulas and surrounding text keep their original reading order.
- Header/footer filtering no longer drops top-band document subtitles, section headings, repeated continuation captions (`财务数据预测表（续）`), or short body lines in the outer bottom band (only the last 5% is treated as a footer). Cross-page repeat removal now applies only near page edges, so repeated chart axis labels (`信号数量`, `波动率差`) survive mid-page. Token recall on all shipped fixtures is now 1.000 (broker fixtures were 0.963–0.982).
- Table phrase fixes no longer rewrite the common phrase `归因于` as `归因子`; the bare `因于→因子` rule was removed.
- Non-factor performance tables keep their real headers (`估计方法大类`, `年化夏普比率`, `月度胜率`) instead of being rewritten to the canonical factor header.
- Leading `表12：…` captions are dropped before header detection; multi-row dual-panel headers (`日均`/`成交额`) are flattened column-wise; footer rows (`请务必阅读正文之后`) are removed instead of rejecting the whole table. A page-13 stock list with 31 rows is now exported instead of losing every name/value.
- Dual-panel splitting now falls back to the unsplit wide grid when every split panel fails, instead of dropping the table.
- Row-by-row table fragments 1–3 pt apart with identical x/width are stitched into one table (20 fragments on a factor page collapse to 4 clean tables with all rows). A collapsed header one cell short is repaired by inserting the missing period cell after the row label.
- Overlapping table extracts (tight + expanded bbox + headerless continuation fragment) are deduplicated by spatial IoU, so rows are no longer emitted two or three times even when the two layouts share little text.
- Cross-page merging no longer joins a new captioned table (`表25：…`) to the previous page's table just because their headers match; continuation captions containing `续` still merge.
- Chart-legend pseudo-tables whose header contains `图N` captions are rejected instead of exported as data tables.
- 2-column numeric-only grids (`0.8 | 2500`) are rejected as chart-axis ticks; labelled 2-column metric tables are still accepted.
- Transposed chart-series grids (one label + numeric columns, or sparse wide rows) are rejected so the per-page table cap keeps the real data table instead of chart legends.

### Added

- `--table-backend rapidtable` — optional 7 MB RapidTable/SLANet ONNX table-structure backend (`uv sync --extra rapidtable`); default text-layer path is unchanged.
- Balanced now skips OCR on `needs_ocr` pages that already contain 80+ characters of text, preventing small-model OCR from replacing clean text (40-file balanced 1–10: 0.9927/301 s → 0.9970/45 s, zero file losses vs MinerU flash). lite/quality keep their existing OCR routing.
- Scan OCR recovery: higher-resolution render for scanned/thin-text pages, autocontrast + unsharp preprocessing (`prepare_scan_bytes`), and one 300-DPI retry when the first OCR pass yields <40 chars.
- `formula_ocr_limit` plumbed through `reconstruct_document_pages`; `max-quality` gets 16 image formula OCRs per document while balanced keeps the existing cap of 4.
- Text-table fallback for thin `TABLE_CANDIDATE` pages (captioned image / wireless tables) on balanced/quality.
- `docs/edge_parser_gap.md` — prioritized gap analysis versus current edge parsers, with in-repo numbers quoted verbatim.
- `scripts/audit_text_recall.py` — reproducible token-recall audit for any PDF corpus; CI gates the shipped fixtures at **1.000** recall.
- `scripts/compare_mineru.py` + `docs/bench/mineru_comparison.md` — fair same-PDF/same-page comparison against MinerU 4.4.3. FinReportParser lite ties annual metrics (26/26) and broker per-page table structure, wins cross-page merging on the synthetic broker fixtures (2/2 vs 0/2), leads real-report text completeness (0.9970 vs 0.9916/0.9705) and wall time (14.9 s vs 45.1/176.3 s), and is 3.0–11.8× faster on the real subset (3.4–7.7× annual, 44.2–57.4× broker). The broker fixtures are synthetic/in-sample; docs state that limitation explicitly and add a scored held-out real 600519 pages 11–12 table (16/16 rows in one table vs MinerU 11/16 split).
- Rust lite core now extracts text page-by-page (`pdf-extract::extract_text_by_pages`), preserving page boundaries; previously a 22-page report was emitted as a single page in JSON/Markdown when the extractor omitted form feeds.

### Changed

- Optional structure backends (Paddle/MinerU/RapidTable) degrade gracefully when missing; a real `ImportError` in the table pipeline is no longer misreported as an install problem. RapidTable backend selection is covered by a factory test.
- The derived page-cache directory now uses the same sanitized stem as output files, so a PDF named `...pdf` cannot write cache/traces outside `out_dir`.
- Table output no longer duplicates every percentage with a locale variant (`73.22% 73,22%`); `dualize_decimal_cells` is now opt-in, since duplicated numbers are noise in Chinese reports.
- Table body drops merged footnote rows (`注1：…`) and wrapped prose rows instead of swallowing them as data; the note text stays in the document flow.
- Recognition rules are no longer keyed to fixture/broker identity: removed company/brand allowlists (`HAITONG`/`海通证券`/`华泰研究`/…), academic journal/author names, exact OCR-garbage markers, and broker email domains from header/footer, table-quality, sanitize, and chart-noise paths. `tests/unit/test_no_fixture_hardcodes.py` guards against reintroduction; remaining lists are general financial vocabulary/OCR-confusion lexicon, not per-document answers.
- Table repair rejoins split date cells (`2008 | -04` → `2008-04`) and blocks column realignment from re-splitting them; rejected pseudo-table tokens are salvaged instead of silently dropped. Recovers real CTA chart-axis dates without document-specific rules; CTA pages 1–10 text recall 0.9882 → 1.0000 (axis dates 0/10 → 10/10).
- Lite/fast profile skips per-page `gc.collect()` when no OCR/structure/VLM engine is loaded; heavy profiles keep it. Same-session alternating A/B medians: broker 0.177 s → 0.116 s, annual 4.711 s → 4.163 s, real 14.183 s → 12.721 s; annual table output is byte-identical.
- Math span wrapping: whole equations get one `$...$` (no more `$f(x) =$ ax + b`), multi-line equations joined before conversion, parenthesised all-caps acronyms (TTM/ROE/ETF) and mixed-case finance acronyms (VaR/CVaR/YoY/QoQ) no longer become subscripts, CJK label lines are left untouched, and trailing punctuation stays outside math.
- Inference server: per-request timeout, 64 MiB IPC frame limit, non-blocking accept loop, serialized engine access, safe stale-socket handling (never unlinks a regular file/symlink), mode-0600 socket, readiness event, and clean shutdown.
- Batch server startup uses a private temp socket, waits for readiness, and terminates/joins the child reliably; sockets are cleaned up on every exit path.
- Page cache writes are atomic (`fsync` + rename), cache keys reject path separators, corrupt entries are skipped consistently, and `load_all_page_results` is restricted to the current document's keys — a user-provided shared `cache_dir` no longer leaks pages from another PDF or an older page limit.
- Markdown/JSON outputs are published atomically (`fsync` + rename); a failed or interrupted write keeps the previous complete file and leaves no `.tmp` residue. Output stems are flattened/validated so a PDF named `..pdf` cannot write outside `out_dir`.
- PyMuPDF is imported as `import pymupdf as fitz` everywhere, removing the `import fitz` deprecation warning on PyMuPDF ≥1.26 while staying compatible with the pinned 1.24 baseline.
- `finreportparser batch` accepts `--profile` / `--workers` and only overrides `mode`/`resume` when explicitly passed; `parse` preserves config-file `resume` when the flag is omitted. Hidden files and macOS AppleDouble `._*.pdf` resource forks are skipped.
- Config loading wraps YAML/validation failures in `ConfigError`; `auto_detect_device` only reports CUDA when a Paddle device is actually present.
- Table quality: stronger author/certificate card rejection (SAC ids, 联系人/联系信息, dual-panel prose) and an occupancy gate so empty OCR/structure tables cannot replace denser text-layer grids.
- Reading order: full-width formula fragments are no longer treated as banners that break column order.

### Fixed

- `PageBlock` had a duplicate `type` field that shadowed `BlockType`; the enum is now preserved.
- `OcrLine` gained the `type` field used by the Pix2Text page-element path (previously `TypeError` → silently empty results).
- `FormulaMeta.source` accepts `smolvlm` (previously a Pydantic `Literal` validation error on the SmolVLM formula path).
- CI: `ruff format --check`, `ruff check`, and `mypy src/finreportparser` are green.
- `pytest` registers the `pix2text` marker (unknown-mark warning removed); README document-count rows now say 407 docs consistently.

## [0.5.0] - 2026-08-01

### Added (large eval)

- `scripts/generate_eval_corpus.py` / `scripts/eval_large_corpus.py` for ≥200 zh+en digital PDFs and vertical_pass accuracy reporting.
- Integration tests `tests/integration/test_large_corpus.py`.


### Added

- **Vertical evaluation harness** `scripts/eval_vertical.py` + [docs/vertical_eval.md](docs/vertical_eval.md): reproducible offline metrics on digital/broker fixtures (lite/balanced).
- Integration `tests/integration/test_vertical_eval.py` and unit gates `tests/unit/test_vertical_quality_gates.py` (dual-panel junk reject, TABLE caption routing, broker table integrity).
- Stronger table quality gates for English dual-panel Intercept debris; English metric names / YoY snippets; PyMuPDF `find_tables` text-layer fallback; same-page table dedup and per-page table cap.
- English digital pages no longer false-positive `needs_ocr` solely from low CJK ratio (was skipping all text-layer tables).

### Changed

- Package version **0.5.0** — vertical OSS flagship surface (eval docs, dual-stack story, CI vertical gate).
- `is_acceptable_table` score floor raised to **0.42** to drop marginal dual-panel scraps.
- README: install / profiles / vertical eval / CLI smoke aligned with shipped behavior.

### Fixed

- Text-layer tables skipped on pure English pages (`needs_ocr` misuse).
- Dual-panel academic Intercept/Panel r1 junk tables accepted as high-score GFM.
- Structure vs text-layer table selection prefers clearer period headers (earlier 0.4.x).

## [0.4.1] - 2026-07-30

### Added

- Real Paddle integration suite `tests/integration/test_paddle_real.py` (OCR / PPStructureV3 / PaddleVL / Edge hybrid / lite+balanced e2e).
- Pipe-text fallback for digital PDF tables when word-box column inference fails.
- OCR result parsing hardened for PaddleOCR 2.x/3.x; low-confidence and zero-bbox filtering.
- Chart fusion: override SmolVLM pie false-positives with OCR bar/line/structure priors.
- Structure wireless-table fallback from overall OCR pipe lines; clearer `paddlex[ocr]` install errors.

### Changed

- `paddle` / `edge` extras require `paddlex[ocr]` for PPStructureV3.
- Second-pass table re-gate drops low-quality tables after repair.
- Table repair: salvage factor headers from chart junk; split multi-code/name cells; wide 14-col factor headers.

### Fixed

- lite profile missing tables on `sample_digital.pdf` (embedded `|` grids).
- Dual-panel horizontal split no longer shatters bond-code lists / factor tables.
- Cover/author cards, chart legends, and date-axis residue filtered as non-tables.
- Structure init no longer re-imports removed `PPStructure` after a failed V3 load (paddlex reinit crash).

## [0.4.0] - 2026-07-30

### Added

- **Rust core crate** `crates/finreportparser` + CLI `finreportparser-rs` (lite path: digital PDF text layer → page blocks → GFM table repair → markdown/JSON).
- Cargo workspace at repo root; shared fixtures under `tests/fixtures/`.
- CONTRIBUTING.md for dual-stack (Python + Rust) development.
- CI job matrix: independent **Python quality** and **Rust core** jobs (no optional ML deps).
- Rust unit tests for extract, table repair (glued numerics / OCR phrases), pipeline on `sample_digital.pdf`.

### Changed

- README documents Python and Rust install/usage.
- `docs/architecture.md` dual-language layout section.

## [0.3.2] - 2026-07-29

### Added

- GitHub Actions CI (ruff, mypy, unit/fusion/vlm tests, lite fixture gate).
- Pre-commit config (ruff + mypy).
- Domain exceptions (`exceptions.py`): `ConfigError`, `DocumentError`, `BackendUnavailable`, …
- CLI: parse quality one-line summary; `doctor` prints version + effective balanced config.
- Tests: CLI, batch runner, EdgeHybridVLM, formula_map, markdown output, quality gate.
- `fusion/table_lexicon.py` extracted from `table_repair` (lexicons only).

### Changed

- Package `__version__` reads from install metadata (`importlib.metadata`).
- Paddle extras use `opencv-python-headless` (drop dual opencv/contrib).
- Unlimited-OCR marked **experimental** in docs/registry/doctor.
- Root local parse dumps (`*_lite.md`) gitignored; `configs/README.md` documents package-local canonical YAMLs.

### Fixed

- CLI docstring: batch already supports multiprocessing when `workers > 1`.
- PaddleVL OCR lines without bbox still feed chart descriptions / mermaid fallback.

## [0.3.1] - 2026-07-29

### Added

- **Profiles** `lite` / `balanced` / `quality` (`--profile`, `profiles.py`) optimizing speed/quality/load.
- **Text-layer table extraction** (`extract/text_tables.py`) — zero OCR/Structure cost for digital PDFs.
- Structure runs only when text tables are weak (`structure_only_if_text_weak`).
- Config flags: `prefer_text_tables`, `allow_structure/ocr/vlm`, `text_table_min_score`.
- `scripts/bench_profiles.py` wall-time + peak RSS harness.
- Unit tests: `test_text_tables`, `test_profiles`, `test_lite_e2e` (real PDF).

### Measured (36-page 华泰转债研报, Apple Silicon, lite)

- ~1.7s wall, ~140MB peak RSS, 40 GFM tables, 0 header/footer residuals, YTM 9-col row OK.

## [0.3.0] - 2026-07-29

Port of production robustness work from ReproAgent (`finreportparser` vendored improvements).

### Added

- **Classify-first charts**: `ChartType` / `ChartClassification`, `vlm/chart_classify.py`, `vlm/edge_hybrid.py` (OCR prior + SmolVLM-256M fusion).
- **Table repair**: `fusion/table_repair.py` (glued multi-metric headers, financial OCR phrase lexicon, column realign, glued `7.24%10.11%` splits).
- **Header/footer stripping**: `fusion/headers_footers.py` (geometry band + patterns + cross-page frequency).
- **Shared engines** in orchestrator (Paddle OCR/structure/VLM loaded once per document).
- Backends: `edge` / `hybrid` VLM; config `max_vlm_images`.
- Package-local `src/finreportparser/configs/` (default/fast/max_quality).
- Unit tests: `test_chart_classify`, `test_table_repair`, `test_headers_footers`.
- Optional extras: expanded `smolvlm` (torchvision/accelerate), new `edge` meta-extra, `formula` (pix2text).

### Changed

- Version **0.2.0 → 0.3.0**.
- PaddleOCR **2.x + 3.x** API compatibility (`paddle_ocr.py`, `structure.py` PPStructureV3).
- Balanced routing: table pages skip VLM; lazy image decode; chart image cap; mermaid only for framework/flowchart.
- `sanitize` / markdown output integrate header-footer strip and chart logo drop.
- README documents edge path and robustness table.

### Fixed

- Chart misclassification as pie for multi-panel methodology diagrams (OCR/VLM fusion overrides).
- Table header glue / empty IC column / common Chinese OCR confusions in factor backtest tables.
- Engine reload OOM (SIGBUS) from per-page PaddleStructure re-init.

## [0.2.0] - 2026-07-14

Internal milestone (git tag `v0.2.0`). Not published to PyPI.

### Added

- Annual-report corpus tooling: `scripts/download_annual_reports.py` (cninfo public API) and `scripts/benchmark_annual.py` with `data/annual/ground_truth.json` (PDFs gitignored).
- Extended financial `METRIC_NAMES` for annual-report balance sheet / income / cash-flow patterns (capped expansion).
- Expanded golden number fixtures for annual-report regression cases.
- `paddle_vl` structured chart description (layout-aware OCR text, not keyword-only stubs).
- `smolvlm` provider with lazy Hugging Face Hub client (`SmolVLM-256M-Instruct`); optional extra `smolvlm`.
- Multi-backend VLM registry wiring: `none` | `paddle_vl` | `smolvlm` | `llamacpp_http` (llama-server sidecar).
- Doctor checks for paddlepaddle, transformers, and `llama-server` on PATH.
- Ruff rule categories `I`, `B`, `UP`; advisory mypy config (`strict = false`).
- Pytest markers: `paddle`, `broker`, `slow`.
- Optional `paddle` extra and documented PaddlePaddle 3.2.0 CPU install path.

### Changed

- Version **0.1.0 → 0.2.0**.
- README synced to v0.2.0 reality (quality modes, VLM backends, annual benchmarks, optional deps).
- `test_benchmark.py` placeholder replaced with real assertions.
- KB benchmark harness accepts CLI mode `max-quality` (hyphen) consistent with `Config.mode`.

### Fixed

- max-quality argparse / pydantic `ValidationError` from `max_quality` vs `max-quality` mismatch.
- Ruff I/B/UP violations across `src/finreportparser/`.
- `llamacpp_http` client uses `httpx.Client(trust_env=False)` so env SOCKS proxies without `socksio` do not break local sidecar calls.
- Paddle 3.2.0 structure path documented with `FLAGS_enable_pir_api=0` for legacy model files.

### Notes

- KB balanced + Paddle: **table_blocks total 27** on the strategy-report suite.
- Annual name metric_recall ≈ **0.31**; value recall limited by unit scale mismatches.
- Full max-quality table path still depends on optional MinerU (`magic-pdf`).
- Tests: **400 passed, 1 skipped** (Wave 3/4 baseline with `FLAGS_enable_pir_api=0`).

## [0.1.0] - 2026-07-11

Initial MVP: PyMuPDF text pipeline, optional PaddleOCR, quality modes, CLI parse/batch/doctor.

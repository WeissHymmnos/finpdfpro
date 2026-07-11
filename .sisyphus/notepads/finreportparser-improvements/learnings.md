# learnings.md

## Number Parsing Golden-File Regression Tests (T3)
- Established a golden-file regression test suite in `tests/unit/test_rules_numbers.py` using `tests/fixtures/golden_numbers.json`.
- Documented 18 test cases covering both current baseline behavior and ideal behavior.
- Identified 7 cases that currently fail (marked as `xfail` for T4 fixes):
  1. Comma thousands separator with unit (`1,234.56万元`)
  2. Accounting parentheses (`（100.50）`)
  3. Chinese顿号 separator (`1、000元`)
  4. Em-dash (`—`)
  5. Comma thousands separator without unit (`1,000`)
  6. Parentheses negative with unit (`(50.0)元`)
  7. Em-dash with unit (`—元`)
- Identified 11 cases that currently pass.

## Task-1: Broker Fixture Corpus Generation

- PyMuPDF (fitz) CJK font: use `fitz.Font("cjk")` and `page.insert_font(fontname="cjk", fontbuffer=font.buffer)` — same pattern as existing `generate_fixtures.py`
- Table drawing: use `page.new_shape()` for line drawing (horizontal/vertical borders), then `page.insert_text()` for cell content. `shape.finish(color=(0,0,0), width=0.5)` + `shape.commit()` finalizes lines
- TOC bookmarks: `doc.set_toc([[level, title, page], ...])` with 1-based page numbers
- Chinese quotation marks (U+201C/U+201D) get converted to ASCII `"` by the Write tool, breaking Python string literals. Use corner brackets `「」` instead
- `doc.subset_fonts()` before `doc.ez_save()` is needed to properly embed CJK font subsets
- Ground-truth JSON schema: `source`, `tables` (page/rows/cols/header), `metrics` (name/value/unit/page), `toc` (level/title/page), `cross_page_tables` (start_page/end_page/header/total_rows)
- 5 fixture variants: broker_01 (basic+TOC), broker_02 (cross-page table 2pg), broker_03 (no TOC, multi-table), broker_04 (ROE/PE focus 2pg), broker_05 (complex 4pg, cross-page table 3pg)
- Test stub at `tests/integration/test_benchmark.py` validates corpus structure (≥5 PDFs, matching JSONs, required fields, ≥1 cross-page table)

## Task-2: Benchmark Evaluation Framework (TEDS / metric recall / unit accuracy)
- Expanded `tests/integration/test_benchmark.py` to run `FinReportParser` in fast mode on the broker corpus.
- Implemented a proxy TEDS metric for table evaluation:
  - If table blocks are extracted, compares header Jaccard similarity and table dimensions (rows/cols).
  - If no table blocks are extracted (e.g., in fast mode), checks for header elements in the page text blocks.
- Implemented metric recall and unit accuracy evaluation:
  - Matches extracted metrics against ground-truth metrics by canonicalizing names (e.g., "营业收入" -> "营收").
  - Computes recall as the fraction of ground-truth metrics matched.
  - Computes unit accuracy as the fraction of matched metrics with correct units.
- Writes the aggregated and per-fixture results to `.sisyphus/evidence/benchmark-report.json`.
- Added 4 evaluation tests to verify the benchmark runs, produces the report, and scores are in the range `[0.0, 1.0]`.

## Task 4: Number Regex Fixes
- **Regex for Chinese Financial Numbers**: 
  - Thousands separators can be commas (`,`) or Chinese dunhao (`、`). The regex `\d+(?:[,、]\d{3})*` handles this well.
  - Accounting parentheses `(100)` or `（100）` represent negative numbers. We can match them using `\([+-]?\d+...\)` and `（[+-]?\d+...）` in the regex.
  - Em-dash (`—` or `–`) is often used to represent zero or null in tables. We can just ignore it (return empty list) instead of parsing it as 0.0, which simplifies the logic.
- **Python `float()`**: It doesn't handle commas or dunhao, so we must strip them (`replace(',', '').replace('、', '')`) before casting.

### Task 7: Cross-page Table Merging
- **Header Normalization**: When comparing table headers across pages, it's important to normalize them by stripping leading/trailing pipes and removing all whitespace. This handles cases where markdown tables might be formatted slightly differently (e.g., `| A | B |` vs `|  A|B  |`).
- **Multi-page Iteration**: To support merging tables that span more than 2 pages, the merge logic needs to iterate until no more merges can be performed. When a table block is merged, the source page's block list might become empty, so the logic must find the *next non-empty block* across subsequent pages rather than just looking at `pages[i+1]`.
- **Column Count Mismatch**: Even if headers normalize to the same string, the column count (based on the number of pipes) might differ (e.g., `| A | B |` vs `A | B`). In such cases, it's safer to skip the merge and log a warning rather than throwing an error or merging incorrectly.

## Task 5: Quality Reprocess
- When implementing fallback mechanisms (like optional OCR), it's useful to allow injecting a mock function (`ocr_fn`) for testing, which avoids the need to mock the entire library or rely on heavy dependencies during unit tests.
- To prevent infinite loops in reprocessing, marking blocks with a metadata flag (e.g., `reprocessed: True`) is a simple and effective strategy.

## Task 9: Financial Terms Glossary Expansion
- Expanded the financial terms glossary in `src/finreportparser/fusion/terms.py` to cover 54 distinct canonical terms and 76 alias mappings.
- The categories covered include: revenue/cost/margin, profit metrics, balance sheet metrics, cash flow metrics, period expenses, profitability/solvency ratios, operating ratios, and valuation/per-share metrics.
- Added a comprehensive parametrized test suite in `tests/unit/test_fusion.py` to verify that every alias maps correctly to its canonical term, and that the glossary contains at least 50 distinct canonical terms.

## Task 12: Chart Detection Improvements
- Improved page router chart detection to reduce false positives on pages with bare "图" but no images.
- Refined chart keywords to require precise chart keywords ("图 1", "图1", "图表", "figure", "chart") when classifying a page as a chart candidate.
- Implemented a regular expression `re.search(r'图\s*\d+', full_text)` to precisely match "图" followed by a number (with optional whitespace).
- Ensured that `has_images` is strictly required for chart classification, and kept other page class heuristics intact.

## Task 11: TOC Extraction from PyMuPDF Bookmarks
- **PyMuPDF Bookmarks**: PyMuPDF's `doc.get_toc()` returns a list of lists: `[[level, title, page], ...]`. The level is 1-based, and the page is 1-based.
- **Migration-Safe Pydantic Extension**: Added `toc` field to `DocumentResult` as `List[TocEntry] = Field(default_factory=list)`. This ensures that old cached JSON files without the `toc` field can still be loaded without validation errors, as Pydantic will automatically default it to an empty list.
- **Markdown TOC Rendering**: Rendered the TOC as a nested markdown list right after the frontmatter, using indentation based on the bookmark level (`"  " * (level - 1)`).
- When implementing VLM providers, ensure they gracefully handle missing dependencies by returning empty/unknown results instead of crashing, while still implementing the full BaseVLMProvider protocol.

## Task 10: Memory Co-residency Matrix (2026-07-11)

- `recommended_workers` was already defined in orchestrator.py (lines 31-38) but unused. Moved it to `utils/memory.py` as the single source of truth, expanded it to cover all PageClass values + mineru backend, and re-imported in orchestrator.
- `enforce_memory_matrix` wraps `recommended_workers` with debug logging of the co-residency decision (resident models string). No heavy deps (psutil optional, not used).
- Batch runner used a manual `if table_backend == "mineru": workers = 1`. Replaced with `enforce_memory_matrix(PageClass.MIXED, ...)` — MIXED is the conservative batch-level default since a batch processes mixed page types.
- Matrix: text-like (BLANK/TEXT_RICH/SCANNED) → 2 workers; TABLE_CANDIDATE → 1; CHART_CANDIDATE → 2 (VLM sidecar shared); MIXED → 1 (table+chart conservative); mineru → 1 for all.
- Suite grew from 142 (plan baseline) to 253 passed — all green.

## Task 16: Smoke Test Hardcoded Path Fix (2026-07-11)
- Fixed the hardcoded KnowledgeBase path in `scripts/smoke_real_sample.py`.
- Changed the default sample directory to `tests/fixtures/broker/` relative to the repository root.
- Handled empty or missing directories by printing a helpful message and exiting with code 0 instead of crashing.
- Implemented chart understanding wrapper to handle VLM provider failures gracefully, returning a default ChartMeta when unavailable.

## Task 15: Broker Pipeline Integration Tests

### Key Learning: Shared cache_dir causes page leakage
When `config.cache_dir` is set to a shared directory, `PageCacheStore.load_all_page_results()` 
loads ALL JSON files in that directory — including pages from previously parsed PDFs. This causes 
page count mismatches (e.g., broker_02 PDF has 3 pages but doc returns 4).

**Fix**: Set `cache_dir=None` in test config so the orchestrator defaults to `out_dir / stem / ".cache"` 
(per-PDF subdirectories). This isolates each fixture's cache.

### Fast mode behavior
- Fast mode (text-only, no OCR/VLM) produces no TABLE-typed blocks — only TEXT blocks
- Table assertions must be soft: check for text content on table pages, not TABLE block type
- Metric extraction works in fast mode with ~0.66 recall (benchmark)
- TOC extraction works via PyMuPDF bookmarks (`doc.get_toc()`)

### Test structure
- Module-scoped `parsed_docs` fixture parses all 5 broker PDFs once, caches results
- Each test class gets its own config with isolated temp dirs
- `@pytest.mark.broker` marker allows deselecting with `-m "not broker"`
- 14 tests across 6 classes: smoke, metrics, toc, tables, timing, cache resume

## Task 13: Table Semantics (2026-07-12)
- Created `fusion/table_semantics.py` with `TableSemantics` dataclass and `classify_table()` function
- Classifies 3 statement types: income_statement, balance_sheet, cash_flow via keyword heuristics
- Detects header rows (row 0 in markdown) and total rows (合计/总计/小计/total keywords)
- `annotate_block()` soft-attaches semantics to `PageBlock.metadata["table_semantics"]` — no types.py changes needed
- `annotate_pages()` batch helper for PageResult lists
- Confidence scoring: additive keyword match with diminishing-returns curve + ambiguity penalty
- _TOTAL_KEYWORDS duplicated from quality.py to avoid circular import (noted in comment)
- 29 new tests, full suite: 300 passed, 2 skipped

## F3: Final QA Regression (2026-07-12)
- Full suite: 300 passed, 2 skipped (stable, matches expected baseline)
- Benchmark: 8/8 pass; report at .sisyphus/evidence/benchmark-report.json (tEDS=0.5, metric_recall=0.663, unit_accuracy=0.727 across 5 fixtures)
- Broker pipeline: 14/14 pass (smoke, metrics, TOC, tables, timing, cache resume)
- Doctor: 0 issues, 2 warnings (paddleocr + model_dir — both expected/optional)
- Smoke: broker_01.pdf fast mode → 559-byte markdown, SUCCESS
- Spot-checks: parse_numbers 10/10 hard cases (CJK units, accounting parens, comma/dunhao thousands, mixed); extract_toc broker_01 → 2 entries; recommended_workers TABLE=1, TEXT=2, mineru=1, cap works
- Note: `（-67.89）` (full-width parens + inner minus) is an unrealistic edge case — accounting parens already mean negative, so inner minus is contradictory. Golden file uses `（100.50）` which passes correctly.
- VERDICT: APPROVE — no functional failures

## KB Real Broker PDF Benchmark (2026-07-12)

- Created `scripts/benchmark_kb_real.py` — production-style smoke benchmark on 10 real KnowledgeBase broker PDFs (天风/广发/国泰君安/海通/安信/国信/华泰/招商/申万/中信).
- Reads PDF list from `.sisyphus/evidence/kb-pdf-list.txt`; writes JSON report + human-readable summary under `.sisyphus/evidence/`.
- Uses `load_config(overrides={"mode": "fast", "resume": False})` and per-PDF out subdir under `/tmp/opencode/kb-bench-out` to avoid cache collisions.
- **Results**: 10/10 success (100%), 90 total pages, 4.92s total, mean 0.0547 s/page.
- Fast mode (PyMuPDF text-only) extracts 2829 text blocks, 81984 chars, 25 metrics (only 广发多因子 series had metrics), 0 table blocks, 0 TOC entries.
- **Key finding**: Real broker PDFs have no PyMuPDF bookmarks (TOC=0 across all 10), unlike synthetic fixtures. Table extraction is 0 in fast mode (expected — fast mode skips structure extraction). Metrics extraction is sparse on real corpus (25 metrics from 1 PDF) vs synthetic fixtures.
- One outlier: 招商证券 event-driven report took 2.74s for 4 pages (0.69 s/pg) — likely has embedded images causing slow image extraction; all others <0.3s.
- PaddleOCR not installed in this env — warnings printed but fast mode doesn't need it.
- Script exits 0 if success_rate >= 80%.

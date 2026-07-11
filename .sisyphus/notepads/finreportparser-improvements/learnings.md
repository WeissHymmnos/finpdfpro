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

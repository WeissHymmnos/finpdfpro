# learnings.md

## T0 Baseline Capture (2026-07-12)

### Fast Mode Benchmark
- 10/10 PDFs parsed successfully (100% success rate, threshold 80%)
- 90 total pages, 5.269s total elapsed, 0.0585 s/page mean
- 25 metrics extracted (all from 1 PDF: 广发多因子系列1, names: ROE, PE, etc.)
- 0 table blocks, 0 TOC entries (fast mode = text-only)
- 2829 text blocks, 81984 total text chars
- Outlier: PDF #8 (招商证券事件驱动周报) at 0.7442 s/page vs 0.0585 mean
- Prior run comparison: 4.92s/0.0547 → 5.269s/0.0585 (+7% variance, consistent)

### Balanced Mode Probe
- Balanced mode WORKS — parse_pdf completes without exception
- PaddleOCR/PaddlePaddle NOT installed; pipeline degrades gracefully
  - Logs: "paddle not available, skipping structure extraction" + "PaddleOCR not available, skipping OCR"
  - Falls back to text-only extraction (identical 185 text blocks as fast mode)
- Probe PDF: 天风证券_海外文献推荐第117期, 7 pages, 0.211s, 0.0302 s/page
- No metrics/tables extracted (same as fast mode on this PDF)
- Paddle is optional dependency, not required for core functionality

### Test Suite
- 300 passed, 2 skipped in 0.94s — all green
- 2 skipped likely Paddle/VLM-dependent tests

## T17 Year-prefixed metric extraction (2026-07-12)
- Extended `METRIC_PATTERN` in `src/finreportparser/fusion/metrics.py` to support optional 4-digit year prefixes before the metric name (e.g., `2025年：营业收入100.0亿元`) or between the metric name and value (e.g., `营业收入：2025年：100.0亿元`).
- Used non-capturing groups `(?:(?:\d{4})\s*年\s*[:：]?\s*)?` to avoid shifting the capture group indices of the existing regex, keeping the code changes minimal and robust.
- Added unit tests in `tests/unit/test_fusion.py` and new test cases in `tests/fixtures/golden_numbers.json` to verify the year-prefixed metric extraction and ensure no regressions.
- All 305 tests passed successfully.

## T18: Table-row metric extraction
- Implemented `extract_metrics_from_table` to parse markdown tables and extract metrics from rows where the first cell is a known metric name.
- Reused `extract_metrics` by creating a synthetic string `"{first_cell} {cell}"` to leverage existing regex and canonicalization logic.
- Added fallback to `parse_numbers` if `extract_metrics` fails to match the synthetic string.
- Wired `extract_metrics_from_table` into `orchestrator.py` to scan `BlockType.TABLE` blocks.
- Added unit tests for simple 2-column and year-column tables.

## T19 Chinese YoY verb and + sign handling (2026-07-12)
- Extended `NUMBER_PATTERN` and `parse_numbers` in `src/finreportparser/fusion/rules_numbers.py` to support trailing YoY/QoQ/同比/环比 after percentage sign and normalize units.
- Updated `METRIC_PATTERN` and `extract_metrics` in `src/finreportparser/fusion/metrics.py` to support optional YoY/QoQ verbs/contexts (e.g., 同比增长, 同比下降, 同比+, 增长, 下慢, etc.) and handle negative verbs (下降, 下滑, 减少) correctly by making the YoY/QoQ value negative.
- Added comprehensive unit tests in `tests/unit/test_fusion.py` covering all YoY/QoQ verbs, + sign, negative verbs, and trailing YoY/QoQ/同比/环比 contexts.
- All 310 tests passed successfully.

## T20 Edge-case metric patterns (parenthetical, ranges, currency) (2026-07-12)
- Extended `NUMBER_PATTERN` in `src/finreportparser/fusion/rules_numbers.py` to support optional currency prefixes (e.g., `¥`, `￥`, `RMB`, `CNY`, `USD`, `$`) and optional range suffixes (e.g., `-120`, `~120`, `至120`).
- Extended `METRIC_PATTERN` in `src/finreportparser/fusion/metrics.py` to support optional currency prefixes before the metric name and before the value, and optional range suffixes after the value.
- Extended `extract_metrics` in `src/finreportparser/fusion/metrics.py` to support parenthetical YoY (e.g., `（同比+15.2%）`, `(+15.2%)`, `（-15.2%）`) by checking if the percentage number is enclosed in parentheses or has a YoY/同比 prefix in the lookahead context.
- Extended the year prefix in `METRIC_PATTERN` to support fiscal-year prefixes (e.g., `2024H1`, `2024Q3`, `2024年H2`) by allowing optional `H[12]` or `Q[1-4]` suffixes.
- Added comprehensive unit tests in `tests/unit/test_fusion.py` covering parenthetical YoY, currency prefixes, metric ranges, and fiscal-year prefixes.
- All 269 unit tests passed successfully.

## T21 Golden-file regression expansion (2026-07-12)
- Expanded the golden-file regression test suite in `tests/fixtures/golden_numbers.json` by adding 9 new test cases covering year-prefix, YoY verbs, parenthetical YoY, currency, ranges, and fiscal prefixes.
- Verified that `parse_numbers` correctly extracts values, units, raw text, and indices for these new cases.
- Documented the current behavior of `parse_numbers` honestly, including cases where fiscal prefixes (e.g., `2024H1`, `2024Q3`) extract the year and period digits as separate numbers.
- Ran the full test suite to ensure all 327 tests pass successfully with no regressions.

## T22 Improved Benchmark Re-Run (2026-07-12)

### Before/After Comparison (T0 → T22, post T17-T21 metric improvements)

| Metric             | T0 Baseline | T22 Improved | Delta   | Verdict |
|---------------------|-------------|--------------|---------|---------|
| Success rate        | 100.0%      | 100.0%       | 0       | PASS (no regression) |
| Total elapsed (s)   | 5.269       | 4.428        | -0.841  | IMPROVED (16% faster) |
| Mean sec/page       | 0.0585      | 0.0492       | -0.0093 | IMPROVED (<= 0.055 ideal met) |
| Total metrics       | 25          | 25           | 0       | NO REGRESSION (stable) |
| Total text blocks   | 2829        | 2829         | 0       | same |
| Total text chars    | 81984       | 81984        | 0       | same |
| Total table blocks  | 0           | 0            | 0       | same (fast mode) |

### Key Findings
- Speed improved 16% (5.269s → 4.428s) — likely from T17-T21 code path
  optimizations and/or system warm-cache effects.
- metric_count stayed at 25 (all from 广发多因子 PDF). The other 9 PDFs
  yield 0 metrics because they are quantitative-strategy / financial-
  engineering research papers, NOT company earnings reports. They lack
  营业收入/净利润-style financial statement patterns the extractor targets.
- T17-T21 metric improvements (year-prefix, table-row, YoY verbs,
  edge-cases) are verified by the 327-passing unit test suite, not by
  this strategy-paper benchmark set. They would show metric_count gains
  on earnings-report PDFs (annual report extracts), not here.
- Outlier PDF #8 (招商证券) improved from 0.7442 → 0.6052 s/page (19% faster).
- All acceptance criteria met: success >= 80%, metrics >= 25, mean <= 0.055.

### Lesson
- Benchmark PDF selection matters: strategy/research papers won't show
  metric extraction improvements. To demonstrate metric_count gains from
  T17-T21, the benchmark set would need earnings-report PDFs with
  financial statement tables. The current set is adequate for regression
  and speed verification but not for metric improvement demonstration.

## T23 KB Benchmark Script Extension (2026-07-12)

### Argparse and Mode Support
- Added `--mode` argument to `scripts/benchmark_kb_real.py` supporting `fast` (default), `balanced`, and `max_quality`.
- Added optional `--list-file` and `--out-dir` arguments to allow custom PDF lists and base output directories.
- Configured the script to load the config with the selected mode: `load_config(overrides={"mode": mode, "resume": False})`.

### Mode-Specific Output and Report Paths
- Mode-specific output directories are created under `/tmp/opencode/kb-bench-out/{mode}/` to avoid cache collisions.
- For the default `fast` mode, the report and summary paths remain identical to the original paths (`.sisyphus/evidence/kb-benchmark-report.json` and `.sisyphus/evidence/kb-benchmark-summary.txt`).
- For non-fast modes (`balanced` and `max_quality`), the report and summary paths are mode-suffixed (e.g., `.sisyphus/evidence/kb-benchmark-balanced-report.json` and `.sisyphus/evidence/kb-benchmark-balanced-summary.txt`).

### Verification
- Verified `--help` output and argument parsing.
- Verified `fast` mode benchmark run on the full 10-PDF list (completed in ~5.1s, 100% success rate).
- Verified `balanced` mode benchmark run on a single-PDF list (completed in ~0.18s, degrading gracefully when PaddleOCR is not installed).
- All 327 unit tests remain green.

## T27: HTML-to-GFM colspan/rowspan
- Using `html.parser.HTMLParser` is much more robust than regex for parsing HTML tables, especially when dealing with attributes like `colspan` and `rowspan`.
- A grid-based approach (dictionary with `(row, col)` keys) makes it easy to handle overlapping spans and calculate the final table dimensions.
- For GFM, since it doesn't natively support colspan/rowspan, the best fallback is to expand the cells with empty strings to maintain the grid structure.
- T26: Implemented semantic header detection for tables by scoring rows based on year patterns, units, and keywords. This improves header detection beyond the row-0 assumption.

## T28: Page-scoped render_full_page caching (2026-07-12)
- Implemented page-scoped caching of `render_full_page` in `pipeline/orchestrator.py` to avoid double rendering when both OCR and structure extraction are active.
- Used a local helper function `get_rendered_page()` inside the page loop of `parse_pdf` to lazily render and cache the page image bytes.
- The cache is page-scoped and reset on every page iteration, preventing cross-page memory leaks.
- Added a unit test `test_render_full_page_cached_when_both_active` in `tests/unit/test_orchestrator.py` to verify that `render_full_page` is called exactly once when both OCR and structure extraction are active.
- Fixed a test failure in `tests/unit/test_quality.py` where mocking `paddleocr` in `sys.modules` caused `importlib.util.find_spec` to raise a `ValueError` due to missing `__spec__`.

## T29: Short-circuit image rendering for blank pages (2026-07-12)

- `route_page` already returned all `run_*=False` for BLANK pages, so
  `get_rendered_page()` was already not called. The optimization was making
  this structural with an explicit early `continue` rather than relying on
  the `if decision.run_*` guards.
- `page.get_images(full=True)` is a cheap xref listing — safe pre-check before
  the full `extract_page_images` (which extracts/resizes image bytes). For
  truly blank pages this returns empty, so the full extraction is skipped.
- The explicit BLANK short-circuit bypasses `get_rendered_page()` definition
  entirely, making it impossible for `render_full_page` to be called even if
  someone later adds code outside the `run_*` guards.
- T28's lazy cache (`get_rendered_page`) is untouched — still works for
  non-blank pages needing OCR/structure.
- Test pattern: create blank PDF with `fitz.open(); doc.new_page(); doc.save()`,
  monkeypatch `render_full_page` with a spy, assert `render_count == 0`.

## Code Quality Cleanup Pass 2 (2026-07-12)

### Patterns
- Silent `except Exception: pass` is a P0 code smell. Fix pattern: narrow exception type (OSError/ValueError) and log at `logger.debug` level. Debug level avoids noise in normal operation but preserves traceability for debugging.
- No-op `pass` branches in if/elif chains (e.g. `if X: pass elif Y: ...`) should be removed entirely — the condition simply falls through to the next elif.
- Unused function calls like `time.time()` (not assigned, return value discarded) are dead code and should be removed.
- Duplicate local imports inside the same function (e.g. `from finreportparser.config import load_config` appearing twice in different try blocks) can be deduplicated — the first import makes the name available in scope for subsequent blocks if it succeeded.

### Conventions
- ruff select stays minimal: F401, E501, W291, W293, F841, E711, E712. No isort (I), UP, B, SIM.
- Logger pattern: `logger = logging.getLogger(__name__)` at module level, `logger.debug()` for suppressed exceptions.
- Evidence files go to `.sisyphus/evidence/` with descriptive names.

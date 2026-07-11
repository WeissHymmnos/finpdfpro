# decisions.md

## Task-1: Broker Fixture Corpus Generation

- **Decision**: Created separate `scripts/generate_broker_fixtures.py` rather than extending `generate_fixtures.py` — keeps broker fixtures independent and regeneratable without affecting base fixtures
- **Decision**: Used synthetic content only (fictional company names like "某科技公司") — no real broker data, fully offline-reproducible
- **Decision**: Ground-truth JSON uses simplified schema with `tables`, `metrics`, `toc`, `cross_page_tables` fields — aligns with suggested schema from task spec
- **Decision**: broker_03 intentionally has no TOC to test the "optional TOC bookmarks" requirement
- **Decision**: broker_02 and broker_05 have cross-page tables (2-page and 3-page spans) to cover the "at least one multi-page table case" requirement
- **Decision**: Test stub validates corpus structure only (not parser output) — full benchmark harness deferred to T2
- **Decision**: Used `「」` corner brackets instead of Chinese double quotes `""` to avoid Write tool encoding issues

## Task-6: Table Sum Consistency Check Integration

- **Decision**: Chose Option A (wire `check_table_sum_consistency` into production path).
- **Decision**: Integrated the check inside `run_quality_checks` in `src/finreportparser/fusion/quality.py` to avoid file ownership conflicts with T7 (`tables_cross_page.py`) and T4 (`rules_numbers.py`).
- **Decision**: Implemented a robust heuristic parser `check_table_consistency_in_markdown` that identifies total/subtotal rows (using keywords like "合计", "总计", "总额", "小计", "total", "sum", "subtotal") and checks the sum of non-total rows above them against the total row values.
- **Decision**: Recorded sum mismatches as soft warnings in `doc.quality["table_sum_warnings"]` rather than raising errors, ensuring the pipeline does not block on sum inconsistencies.

## Task 9: Financial Terms Glossary Expansion
- **Decision**: Expanded the glossary to 54 distinct canonical terms and 76 alias mappings, exceeding the requirement of >=50 canonical terms.
- **Decision**: Grouped the terms logically into 8 financial categories to ensure comprehensive coverage of financial statements and ratios.
- **Decision**: Implemented parametrized tests using `pytest.mark.parametrize` to test every single alias mapping, and added a size test to enforce the >=50 canonical terms constraint.

## Task 12: Chart Detection Improvements
- **Decision**: Replaced the broad "图" keyword in `chart_keywords` with a precise regex check `re.search(r'图\s*\d+', full_text)` to match "图 1", "图1", etc.
- **Decision**: Kept the existing `len(full_text) < 200` heuristic for pages with images to preserve classification of short pages with images as chart candidates.

## Task 11: TOC Extraction from PyMuPDF Bookmarks
- **Decision**: Defined a `TocEntry` Pydantic model in `types.py` to represent each bookmark entry with `level`, `title`, and `page`.
- **Decision**: Used `open_pdf` from `finreportparser.extract.pdf_text` to open the PDF safely and extract bookmarks.
- **Decision**: Handled exceptions gracefully in `extract_toc` by returning an empty list if the PDF is encrypted, corrupt, or has no bookmarks.
- **Decision**: Rendered the TOC in markdown as a nested list using anchor links to pages (e.g., `[Title](#page-N)`).

## Task 16: Smoke Test Hardcoded Path Fix (2026-07-11)
- **Decision**: Used `Path(__file__).resolve().parent.parent / "tests/fixtures/broker"` to resolve the default directory relative to the repository root, ensuring the script works regardless of the current working directory.
- **Decision**: Printed a helpful message explaining how to set `FINREPORTPARSER_SAMPLE_DIR` or ensure the default directory exists when the directory is missing or empty, and exited with code 0 to prevent CI/CD or smoke test failures when fixtures are not present.

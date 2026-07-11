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

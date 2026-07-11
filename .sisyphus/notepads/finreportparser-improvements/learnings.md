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

# Draft: FinReportParser Competitive Evaluation

## Research Questions
- What are the current strengths and weaknesses of FinReportParser?
- How does it compare to Marker, MinerU, Docling, PaddleOCR, etc. on speed, accuracy, and optimization?
- Is it genuinely better/faster/more accurate for Chinese financial broker reports?

## Methodology
- Codebase audit via `explore` agent (architecture, completeness, performance, accuracy, stubs)
- External benchmark/literature review via `librarian` agent (TEDS, OmniDocBench, project-specific claims)

## Scope Boundaries
- INCLUDE: Current project capabilities, gaps, and comparative benchmark data
- EXCLUDE: Writing new code or modifying the project

## Codebase Findings (from audit)
### Working Components
- `src/finreportparser/extract/pdf_text.py` — PyMuPDF text extraction with CJK garbled-text detection
- `src/finreportparser/pipeline/page_router.py` — 6-class page routing (blank/text/scanned/table/chart/mixed)
- `src/finreportparser/pipeline/reconstruct.py` — reading-order reconstruction
- `src/finreportparser/batch/cache.py` — SHA256 page cache with resume
- `src/finreportparser/batch/runner.py` — multiprocessing batch runner
- `src/finreportparser/fusion/rules_numbers.py` — number/unit regex (亿元, 万元, %, YoY, QoQ)
- `src/finreportparser/fusion/terms.py` — 15-term Chinese finance glossary
- `src/finreportparser/fusion/metrics.py` — regex-based metric extraction
- `src/finreportparser/fusion/tables_cross_page.py` — header-matching cross-page table merge
- CLI + doctor command

### Stubs / Incomplete
- `src/finreportparser/vlm/paddle_vl.py` — entire file is `class PaddleVLProvider(NullVLM): pass`
- `src/finreportparser/vlm/registry.py` — smolvlm returns NullVLM
- `src/finreportparser/fusion/quality.py:4-5` — `reprocess_low_conf` is `return doc` no-op
- `src/finreportparser/fusion/rules_numbers.py:38-39` — `check_table_sum_consistency` never called
- `src/finreportparser/pipeline/orchestrator.py:34` — per-page multi-process noted as T28 (unimplemented)
- Memory co-residency matrix is documentation-only; not enforced in code
- 91 tests, 89 pass, 2 skipped; no real broker PDF integration tests

### Known Fragility
- Number regex misses parenthetical negatives `(1.23%)`, RMB/CNY notation, 半年/半年度
- Cross-page table merge requires exact string header equality
- Chart detection uses substring `图` — high false positives
- CJK ratio threshold 0.30 is arbitrary
- No real table semantic understanding; no chart data extraction

## External Benchmark Findings (from research)
### OmniDocBench v1.6 (end-to-end document parsing)
- MinerU2.5-Pro: 95.75 overall
- GLM-OCR: 95.22
- PaddleOCR-VL-1.5: 94.93
- MinerU-Pipeline: 86.47
- olmOCR: 85.74
- Marker: 78.44

### TEDS (table structure)
- PaddleOCR SLANet: 95.89
- Docling TableFormer: 97.9% on DocLayNet
- pdfmux: 0.911
- Marker: 0.816 / 0.907 (w/ LLM)
- MinerU pipeline: ~90

### Speed (pages/sec)
- PyMuPDF: ~100 CPU
- pdfmux: ~20 CPU
- Marker GPU: ~6.1
- Docling GPU: ~3.2; CPU: ~0.3-1
- PaddleOCR PP-StructureV3: ~2-5 GPU
- MinerU pipeline CPU: ~1

### Finance-Specific Rules
- None of the general tools have native 亿元, 归母净利润, YoY/QoQ, ROE/PE normalization, cross-table reconciliation, or chart semantic parsing.

## Preliminary Verdict
- "Better": plausible only in narrow finance-metric domain if rules are comprehensive
- "Faster": likely true vs VLM-based solutions on CPU, but not vs PyMuPDF-only
- "More accurate": conditional — only if compared to same class (pipeline/CPU), not VLM-based SOTA
- "All open-source alternatives": overclaim — MinerU2.5-Pro (95.75) and PaddleOCR-VL-1.5 (94.93) are clearly ahead on general benchmarks

## Final Synthesis In Progress


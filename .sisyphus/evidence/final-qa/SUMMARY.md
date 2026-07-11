# Final QA Regression Summary — F3 FinReportParser

Date: 2026-07-12

## Evidence Files

| # | File | Command |
|---|------|---------|
| 01 | 01-pytest-full.txt | `uv run pytest tests/ -q` |
| 02 | 02-benchmark.txt | `uv run pytest tests/integration/test_benchmark.py -v` |
| 03 | 03-broker-pipeline.txt | `uv run pytest tests/integration/test_broker_pipeline.py -v` |
| 04 | 04-doctor.txt | `uv run python -m finreportparser.cli doctor` |
| 05 | 05-smoke.txt | `uv run python scripts/smoke_real_sample.py` |
| 06 | 06-spotcheck.txt | spot-check: parse_numbers / extract_toc / recommended_workers |

## Results

### 1. Full test suite
```
300 passed, 2 skipped in 1.11s
```
Matches expected ~300 passed 2 skipped.

### 2. Benchmark tests
```
8 passed in 0.15s
```
All benchmark corpus and evaluation tests pass. Benchmark report regenerated at
`.sisyphus/evidence/benchmark-report.json` with scores in valid range:
- tEDS: 0.5
- metric_recall: 0.663
- unit_accuracy: 0.727
- 5 fixtures covered (broker_01..05)

### 3. Broker pipeline integration
```
14 passed in 0.36s
```
Covers: smoke parse, page counts, metrics, TOC, tables, timing, cache resume.

### 4. Doctor
```
OK    0 issues, 2 warning(s)
```
Warnings are expected/optional: paddleocr not installed, model_dir not yet created.

### 5. Smoke test (real sample)
```
SUCCESS: Generated markdown file size: 559 bytes
```
Parsed `tests/fixtures/broker/broker_01.pdf` in fast mode, produced markdown + JSON.

### 6. Spot-checks
- **parse_numbers hard cases**: 10/10 OK
  - CJK units (亿元, 万元, 万, 元), %, YoY, 同比, 环比
  - Accounting parentheses (full-width and half-width) → negative
  - Comma thousands separators (both `,` and `、`)
  - Mixed multi-number text
  - No-number text → empty
- **extract_toc broker_01**: 2 entries (投资要点, 财务概览) — non-empty, well-formed
- **recommended_workers**: TABLE_CANDIDATE=1 (paddle and mineru), TEXT_RICH=2, string variant + cap works

## Verdict

```
Scenarios [300/300 pass, 2 skip] | Benchmark [8/8] | Integration [14/14] | VERDICT: APPROVE
```

No functional failures. All test suites green. Doctor clean (expected warnings only).
Smoke test successful on real broker fixture. Spot-checks confirm parse_numbers,
extract_toc, and recommended_workers behave correctly on hard cases.
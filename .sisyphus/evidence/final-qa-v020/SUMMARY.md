# F3 Real Manual QA — v0.2.0

Date: 2026-07-14  
Working dir: `/home/wh/Documents/finpdfpro`  
Evidence: `.sisyphus/evidence/final-qa-v020/`

## Scenarios

| # | Command / check | Pass criteria | Result | Evidence |
|---|-----------------|---------------|--------|----------|
| 1 | `FLAGS_enable_pir_api=0 uv run pytest tests/ -q --tb=no` | all pass | **PASS** — 400 passed, 1 skipped, EXIT 0 | `01_pytest.txt` |
| 2 | `uv run python scripts/benchmark_kb_real.py --mode fast` | success_rate ≥ 0.80 | **PASS** — 100.0% (10/10), metrics=24, tables=0 | `02_benchmark_kb_real_fast.txt` |
| 3 | `FLAGS_enable_pir_api=0 uv run python scripts/benchmark_kb_real.py --mode balanced` | table_blocks aggregate > 0 | **PASS** — tables=27, success 100%, metrics=62 | `03_benchmark_kb_real_balanced.txt` |
| 4 | `uv run python scripts/benchmark_annual.py --mode fast --max-pages 5` | success_rate ≥ 0.80 | **PASS** — 100% (5/5), metrics=26 (GT value match low by design in smoke) | `04_benchmark_annual_fast.txt` |
| 5 | `uv run finreportparser doctor` | exit 0 / OK | **PASS** — 0 issues, 2 warnings (onnxruntime missing, HPI disabled) | `05_doctor.txt` |
| 6 | `uv run ruff check src/finreportparser/` | clean | **PASS** — All checks passed | `06_ruff.txt` |
| 7 | `git tag -l v0.2.0` | tag present | **PASS** — `v0.2.0` | `07_git_tag.txt` |
| 8 | `grep -c max_quality scripts/benchmark_kb_real.py` | = 0 | **PASS** — count=0 | `08_max_quality_count.txt` |
| 9 | Edge: metrics extract annual pattern (`python -c` + `parse_pdf`) | runs without crash | **PASS** — 3-page smoke on `000001_2023年年度报告.pdf`, text_chars=900, metrics=0 on first 3 pages | `09_edge_metrics_annual.txt` |

**Scenarios: 9/9 pass**

## Integration

| Check | Status |
|-------|--------|
| Unit/integration tests (pytest, PIR off) | PASS |
| Real KB broker PDFs fast | PASS |
| Real KB broker PDFs balanced + tables | PASS |
| Annual report smoke (fast, max-pages 5) | PASS |
| CLI doctor | PASS |
| Lint (ruff) | PASS |

**Integration: 6/6**

## Edge cases

| Case | Status | Notes |
|------|--------|-------|
| Annual metrics extract via `parse_pdf` (first 3 pages) | tested | Completes; 0 metrics on cover/TOC pages (expected for early pages) |
| `max_quality` removed from kb benchmark script | tested | count=0 |
| PIR API disabled (`FLAGS_enable_pir_api=0`) on pytest + balanced | tested | EXIT 0 both |

**Edge cases: 3 tested**

## Notes / non-blocking observations

1. **doctor warnings (non-failing):** onnxruntime not installed (optional); HPI disabled in config.
2. **Annual GT match rates (smoke):** GT found 26.9%, value match 3.9% with `--max-pages 5` — success-rate gate still PASS; full-page/balanced runs needed for metric quality claims.
3. **Fast mode tables:** kb_real fast has 0 table blocks; balanced recovers tables (27) — expected mode difference.
4. **CPU OCR:** balanced run logs GPU unavailable → CPU Paddle path.

## VERDICT

**APPROVE**

```
Scenarios [9/9 pass] | Integration [6/6] | Edge Cases [3 tested] | VERDICT: APPROVE
```

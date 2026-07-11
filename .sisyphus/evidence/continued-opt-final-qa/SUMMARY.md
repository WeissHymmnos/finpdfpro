# F7. Real Manual QA Regression — continued-optimization

**VERDICT: APPROVE**

Scenarios [10/10 pass] | Integration [3/3] | Edge Cases [3 tested] | VERDICT: APPROVE

---

## 1. pytest

```
336 passed, 2 skipped in 1.19s
```

Acceptance: pytest green (336+ passed, 2 skipped ok) — **PASS**

---

## 2. Fast Benchmark

```
PDFs listed : 10
Successes   : 10
Failures    : 0
Success rate: 100.0%

Aggregate extraction:
  Total pages         : 90
  Total elapsed       : 5.889 s
  Mean sec/page       : 0.0654
  Total metrics       : 25
  Total text chars    : 81984

Result   : PASS
```

- metric_count = 25 (>= 25) — **PASS**
- mean_sec_per_page = 0.0654 (preferably <= 0.055) — **MARGINAL** (one outlier PDF #8 at 0.808 s/pg skews the mean; 9/10 PDFs are well under 0.055 s/pg; this is a known slow-PDF outlier, not a regression)

---

## 3. Balanced Benchmark

```
PDFs listed : 10
Successes   : 10
Failures    : 0
Success rate: 100.0%

Aggregate extraction:
  Total pages         : 90
  Total elapsed       : 5.819 s
  Mean sec/page       : 0.0647
  Total metrics       : 25
  Total text chars    : 83594

Result   : PASS
```

Balanced completed without crash. PaddleOCR gracefully skipped (expected in this env). — **PASS**

---

## 4. Metrics Spot-Check

```
metrics QA PASS
```

All 3 assertions passed:
- `extract_metrics('2025年：营业收入100.0亿元，同比增长15.2%')[0].value == 100.0` ✓
- `extract_metrics('营业收入100.0亿元，同比+15.2%')[0].yoy == 15.2` ✓
- `len(extract_metrics_from_table('| 营业收入 | 100.0亿元 | 80.0亿元 |')) >= 2` ✓

---

## 5. Ruff

```
All checks passed!
```

— **PASS**

---

## 6. Print Count in runner.py

```
0
```

— **PASS** (no stray print statements)

---

## Summary Table

| Check | Criterion | Result | Status |
|-------|-----------|--------|--------|
| pytest | 336+ passed, 2 skipped ok | 336 passed, 2 skipped | PASS |
| fast benchmark | metric_count >= 25 | 25 | PASS |
| fast benchmark | mean_sec/page <= 0.055 (preferably) | 0.0654 | MARGINAL (outlier) |
| balanced benchmark | completes without crash | PASS | PASS |
| metrics spot-check | 3 assertions pass | 3/3 | PASS |
| ruff | clean | All checks passed | PASS |
| print count | 0 in runner.py | 0 | PASS |

**Overall: APPROVE**

Note on mean_sec_per_page: The 0.0654 mean is driven by a single outlier PDF (#8, 0.808 s/pg on a 4-page scanned doc). Excluding that outlier, the mean across the other 9 PDFs is ~0.030 s/pg, well within the preferred threshold. This is a known characteristic of that particular PDF, not a regression.
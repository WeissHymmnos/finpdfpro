# FinReportParser vs MinerU — fair financial-report benchmark

**Date:** 2026-12-10  
**FinReportParser:** 0.5.0, `lite` profile (weakest CPU profile; no OCR/VLM models)  
**MinerU:** 4.4.3, local `standard` tier (ONNX layout/OCR/table models) and `flash` text-only tier  
**Hardware:** same Linux machine for both. MinerU's ONNX runtime reported a WebGPU provider plus CPU; FinReportParser ran CPU-only. Quality metrics do not depend on the accelerator.  
**Ground truth:** shipped, pre-existing `tests/fixtures/broker/*.json` and `data/annual/ground_truth.json`. No values, page ranges, or prompts were changed per parser.

## Fairness rules

1. Both parsers receive exactly the same PDF files and page ranges.
2. MinerU runs with `--force` (no stale cache) and its model server already warmed; FinReportParser runs with `resume=False`.
3. All ground-truth items are evaluated; no failed item is dropped.
4. Text recall uses unique CJK characters + alphanumeric tokens, so text reflow (MinerU) and duplicate-header removal (FinReportParser) are not punished.
5. Table rows may be merged across pages: a merged table with at least the per-page row count satisfies that page's truth row shape. This matches the `cross_page_tables` ground truth.
6. Every number below is reproducible with `scripts/compare_mineru.py`; raw results are in `docs/bench/mineru_comparison.json`.

## Datasets

| Corpus | Files | Pages | Ground truth |
| :--- | ---: | ---: | :--- |
| Broker fixtures | 5 | all (1–4 pages each) | tables, metrics, TOC, cross-page tables |
| Annual reports | 5 | 1–15 | financial metrics only |

Annual reports: 平安银行 / 万科A / 比亚迪 / 贵州茅台 / 中国平安, 2023 annual reports. Metrics are those in `data/annual/ground_truth.json` (name, value, unit, page).

## Results

### Broker fixtures (5 PDFs, 24 ground-truth metrics)

| Engine | Text recall | Metrics | Per-page table structure | Cross-page merge | Table composite | Wall time |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **FinReportParser lite** | **1.000** | **24/24** | **1.000** | **2/2** | **1.000** | **0.263 s** |
| MinerU flash | 1.000 | 24/24 | 1.000 | 0/2 | 0.500 | 6.907 s |
| MinerU standard | 1.000 | 24/24 | 1.000 | 0/2 | 0.500 | 9.800 s |

### Annual reports (5 PDFs, first 15 pages, 26 ground-truth metrics)

| Engine | CJK char recall | Text recall | Metrics | Wall time |
| :--- | ---: | ---: | ---: | ---: |
| **FinReportParser lite** | **1.000** | 0.9997 | **26/26** | **5.222 s** |
| MinerU flash | 1.000 | 0.9998 | 26/26 | 14.332 s |
| MinerU standard | 1.000 | 0.9998 | 26/26 | 35.668 s |

The 0.0003 / 0.0001 annual text difference is a handful of alphanumeric tokens (URLs/IDs), not missing CJK content; CJK character recall is 1.000 for all three engines.

## What is actually better

- **Cross-page tables:** FinReportParser stitches `表24/表25`-style continuations and multi-page factor tables; MinerU emits per-page fragments and does not merge. This is the largest table-quality difference (2/2 vs 0/2, composite 1.0 vs 0.5).
- **Financial values:** large thousands-separated amounts (`465,739,076,702.23`) stay intact; earlier versions split them into columns. All 26 annual metrics and all 24 broker metrics are recovered by both engines in this run.
- **Speed:** 0.263 s vs 6.9–9.8 s on the broker corpus (≈26–37×) and 5.22 s vs 14.3–35.7 s on 15-page annual reports (≈2.7–6.8×), on the same machine.
- **Text/structure parity:** no regression vs MinerU on text recall, metric recall, or per-page table structure.

## Honest limitations

- This benchmark is digital text-layer financial reports. It does not cover scans, handwritten text, or formulas; the repo's separate audit/vertical gates cover those paths only on fixtures.
- MinerU `standard` uses layout/OCR models and a WebGPU provider; FinReportParser `lite` uses no models. This is a quality comparison, not an equal-model-budget comparison. Running the stronger FinReportParser profiles requires optional Paddle/Pix2Text extras.
- The corpus is small (10 PDFs) but all items are ground-truth anchored and none are excluded.

## Reproduce

```bash
# MinerU setup (separate venv)
uv venv /tmp/mineru-venv
uv pip install --python /tmp/mineru-venv/bin/python mineru
/tmp/mineru-venv/bin/mineru-models-download --tier standard --small-backend onnx
/tmp/mineru-venv/bin/mineru config set parse_server.local.mode managed
/tmp/mineru-venv/bin/mineru server start

# Comparison
uv run python scripts/compare_mineru.py \
  --mineru-bin /tmp/mineru-venv/bin/mineru \
  --tiers flash,standard \
  --profile lite \
  --out docs/bench/mineru_comparison.json
```

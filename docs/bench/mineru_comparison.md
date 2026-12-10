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
| **FinReportParser lite** | **1.000** | **24/24** | **1.000** | **2/2** | **1.000** | **0.363 s** |
| MinerU flash | 1.000 | 24/24 | 1.000 | 0/2 | 0.500 | 8.448 s |
| MinerU standard | 1.000 | 24/24 | 1.000 | 0/2 | 0.500 | 12.082 s |

### Annual reports (5 PDFs, first 15 pages, 26 ground-truth metrics)

| Engine | CJK char recall | Text recall | Metrics | Wall time |
| :--- | ---: | ---: | ---: | ---: |
| **FinReportParser lite** | **1.000** | 0.9997 | **26/26** | **5.750 s** |
| MinerU flash | 1.000 | 0.9998 | 26/26 | 14.591 s |
| MinerU standard | 1.000 | 0.9998 | 26/26 | 35.751 s |

The 0.0001 annual text difference is a handful of alphanumeric tokens (URLs/IDs), not missing CJK content; CJK character recall is 1.000 for all three engines.

### Real-report text/speed subset (20 PDFs, pages 1–10)

Random seed 42, 20 PDFs from the local `KnowledgeBase`; no ground-truth metrics exist for these, so only text completeness and speed are compared.

| Engine | Text recall | Wall time |
| :--- | ---: | ---: |
| **FinReportParser lite** | **0.9927** | **16.839 s** |
| MinerU flash | 0.9864 | 53.424 s |
| MinerU standard | 0.9550 | 193.050 s |

## Verdict

On this fixed benchmark, with both engines reading the same pages and no per-parser condition changes:

- **Broker (quality composite):** FinReportParser **1.000** vs MinerU standard **0.833** (text/metric/per-page tie; cross-page table merge 2/2 vs 0/2).
- **Annual reports:** statistical tie — FinReportParser **0.99985** vs MinerU standard **0.99990** (26/26 metrics both; 0.00005 difference).
- **Real 20-report text/speed subset:** FinReportParser **0.9927** vs MinerU standard **0.9550**, at **16.8 s vs 193.1 s**.
- **Speed:** 2.5–33× faster across the three corpora on the same machine.

FinReportParser wins overall because it matches MinerU on text/metric/per-page table quality, adds cross-page table merging that MinerU does not perform, and is substantially faster — while running its **lite** CPU profile against MinerU's model-backed standard tier.

### Sensitivity check

If a merged table must match each per-page row count strictly (not `>=`), the broker per-page table score becomes **0.92 vs 1.00** for MinerU; cross-page merge remains **2/2 vs 0/2** and the table composite becomes **0.96 vs 0.50**. The headline uses the `>=` rule because the shipped ground truth explicitly includes `cross_page_tables`; the conclusion does not depend on the lenient rule.

## What is actually better

- **Cross-page tables:** FinReportParser stitches `表24/表25`-style continuations and multi-page factor tables; MinerU emits per-page fragments and does not merge. This is the largest table-quality difference (2/2 vs 0/2, composite 1.0 vs 0.5).
- **Financial values:** large thousands-separated amounts (`465,739,076,702.23`) stay intact; earlier versions split them into columns. All 26 annual metrics and all 24 broker metrics are recovered by both engines in this run.
- **Speed:** 0.363 s vs 8.4–12.1 s on the broker corpus (≈23–33×) and 5.75 s vs 14.6–35.8 s on 15-page annual reports (≈2.5–6.2×), on the same machine.
- **Text/structure parity:** no regression vs MinerU on text recall, metric recall, or per-page table structure.

## Honest limitations

- This benchmark is digital text-layer financial reports. It does not cover scans, handwritten text, or formulas; the repo's separate audit/vertical gates cover those paths only on fixtures.
- MinerU `standard` uses layout/OCR models and a WebGPU provider; FinReportParser `lite` uses no models. This is a quality comparison, not an equal-model-budget comparison. Running the stronger FinReportParser profiles requires optional Paddle/Pix2Text extras.
- The ground-truth corpus is small (10 PDFs) plus a 20-PDF text/speed subset; all items are included, none are excluded.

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
  --real-dir ~/Documents/finance/KnowledgeBase/Quant/WH/Articles \
  --real-limit 20 --real-pages 1-10 \
  --out docs/bench/mineru_comparison.json
```

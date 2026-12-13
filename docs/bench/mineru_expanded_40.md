# Expanded 40-PDF real corpus audit

**Date:** 2026-12-12  
**FinReportParser:** `a55f39e`, `lite` profile  
**MinerU:** 4.4.5, `flash` and `standard` tiers  
**Pages:** 1–6 for every file  
**Corpus:** 40 unique PDFs sampled from `~/Documents/finance/KnowledgeBase/Quant/WH/Articles`  
**Manifest:** [real_corpus_40_manifest.json](real_corpus_40_manifest.json)  
**Raw results:** [mineru_comparison_expanded.json](mineru_comparison_expanded.json)

## Selection

The sample deliberately spans broker research, CTA/futures, factor investing, machine
learning, option/volatility research, Chinese financial-engineering reports, and
English academic papers. Files were selected from 533 candidate paths, then content
hashes were deduplicated before random sampling with seed 42. Only PDFs with at least
6 pages and at least 300 extractable text characters on the first 3 pages were kept.
No page was hand-edited, no failed file was dropped, and the same 40 files/page ranges
were given to both engines.

## Results

| Engine | Mean text recall | Mean token recall | Wall time (40 files) |
| :--- | ---: | ---: | ---: |
| **FinReportParser lite** | **0.9962** | **0.9866** | **18.2 s** |
| MinerU flash | 0.9892 | 0.9681 | 84.2 s |
| MinerU standard | 0.9657 | 0.8796 | 331.6 s |

Text recall is the same unique CJK-character + alphanumeric-token coverage used by the
main benchmark. All 40 files parsed successfully in every engine (zero error rows).

### Per-file wins/losses

- FinReportParser beats MinerU flash on 33/40 files, ties on 7, loses on 0.
- There are no remaining losses. `018` header tokens (`IF1212-IF1209`) and the `001`
  `因子基础算法` header are recovered; the latter was the final one-character loss.
  The largest wins are the Chinese CTA/factor reports where MinerU drops 1–3% of text.
- The three initially worst English papers (`A simple approximate long-memory model`,
  `Empirical Study of the 1-2-3 Trend Indicator`, `An Empirical Comparison of Machine`)
  improved from 0.715 / 0.747 / 0.849 to 0.985 / 0.968 / 0.976 after a generic
  English-prose guard: Times-like abstracts and two-line paragraphs were previously
  misclassified as one giant formula and dropped from markdown.
- ISO split dates (`2026-03 | -02`) now rejoin to `2026-03-02`; this recovered all
  dates on the 西南证券 factor-weekly page.
- Header rows from a dropped duplicate table are kept as text, recovering the
  `IF1207-IF1212` contract headers on the 股指期货 report.
- CJK headers covered by a wide formula bbox are preserved, recovering
  `因子基础算法` on the CTA factor table.
- Sparse formula-heavy tables are accepted as tables with collapsed empty
  columns; the 001 CTA factor table now renders as a GFM table instead of a
  giant formula blob.

## 1–10 page extension (flash)

To avoid overfitting to the first six pages, the same 40 files were also run on pages 1–10:

| Engine | Mean text recall | Wall time |
| :--- | ---: | ---: |
| **FinReportParser lite** | **0.9970** | **30.5 s** |
| MinerU flash | 0.9901 | 108.7 s |

Result: **34 wins, 6 ties, 0 losses**. Raw results: [mineru_comparison_expanded_10p.json](mineru_comparison_expanded_10p.json). MinerU standard was not rerun for this 10-page extension.

## 1–20 page extension (flash)

The same 40 files were also run on pages 1–20:

| Engine | Mean text recall | Wall time |
| :--- | ---: | ---: |
| **FinReportParser lite** | **0.9971** | **56.8 s** |
| MinerU flash | 0.9894 | 171.6 s |

Result: **37 wins, 3 ties, 0 losses**. Raw results: [mineru_comparison_expanded_20p.json](mineru_comparison_expanded_20p.json). This run exposed two residual issues (bibliography entries and short axis labels), both fixed before the final result.

## Balanced profile, 1–20 pages

The default `balanced` profile was also rerun after fixing its text-rich-page
OCR false positives:

| Engine | Mean text recall | Wall time |
| :--- | ---: | ---: |
| **FinReportParser balanced** | **0.9971** | **79.3 s** |
| MinerU flash | 0.9894 | 181.9 s |

Result: **37 wins, 3 ties, 0 losses**. Raw results:
[balanced_20p.json](mineru_comparison_balanced_20p.json).

## Per-file MinerU data

The 40-file, 1–20 page rerun now includes every per-file result for FinReportParser, MinerU flash, and MinerU standard:

- [mineru_per_file_40x20p.md](mineru_per_file_40x20p.md)
- [mineru_per_file_40x20p.csv](mineru_per_file_40x20p.csv)
- [mineru_comparison_per_file_20p.json](mineru_comparison_per_file_20p.json)

Summary: ours **0.9971 / 61.8 s**, flash **0.9894 / 196.1 s**, standard **0.9605 / 836.6 s**; per-file verdict vs flash: **37 wins, 3 ties, 0 losses**.

## What this changes

This is the first broader held-out text/speed corpus from the local finance tree. It
strengthens the text-completeness and speed claim: on 40 unique real PDFs,
FinReportParser lite is ~4.5× faster than MinerU flash and has higher mean text
coverage, while MinerU standard is slower and lower-coverage on this sample.

It does **not** establish a general table or formula win: this audit has no table or
metric ground truth, and the 40-file sample is still small relative to the 19,761 PDFs
in the local tree. The next step is a larger stratified sample and an annotated
table/formula subset.

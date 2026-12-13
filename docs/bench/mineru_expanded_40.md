# Expanded 40-PDF real corpus audit

**Date:** 2026-12-12  
**FinReportParser:** `b1df19c`, `lite` profile  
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
| **FinReportParser lite** | **0.9909** | **0.9812** | **18.5 s** |
| MinerU flash | 0.9854 | 0.9642 | 83.2 s |
| MinerU standard | 0.9620 | 0.8759 | 341.4 s |

Text recall is the same unique CJK-character + alphanumeric-token coverage used by the
main benchmark. All 40 files parsed successfully in every engine (zero error rows).

### Per-file wins/losses

- FinReportParser beats MinerU flash on 30/40 files, ties on 5, loses on 5.
- The largest FinReportParser loss is `006_An Empirical Comparison of Machine.pdf`
  (0.9583 vs 0.9713); the largest wins are the Chinese CTA/factor reports where
  MinerU drops 1–3% of text.
- The three initially worst English papers (`A simple approximate long-memory model`,
  `Empirical Study of the 1-2-3 Trend Indicator`, `An Empirical Comparison of Machine`)
  improved from 0.715 / 0.747 / 0.849 to 0.980 / 0.968 / 0.958 after a generic
  multi-line English-prose guard: Times-like abstracts were previously misclassified
  as one giant formula and dropped from markdown.

## What this changes

This is the first broader held-out text/speed corpus from the local finance tree. It
strengthens the text-completeness and speed claim: on 40 unique real PDFs,
FinReportParser lite is ~4.5× faster than MinerU flash and has higher mean text
coverage, while MinerU standard is slower and lower-coverage on this sample.

It does **not** establish a general table or formula win: this audit has no table or
metric ground truth, and the 40-file sample is still small relative to the 19,761 PDFs
in the local tree. The next step is a larger stratified sample and an annotated
table/formula subset.

# olmOCR-Bench integration

Reproduce allenai [olmOCR-Bench](https://github.com/allenai/olmocr/tree/main/olmocr/bench)
scoring against FinReportParser (and optional Marker / MinerU baselines).

## Layout

```text
{SCRATCH}/olmocr_bench/
  bench_data/pdfs/<category>/*.pdf   # from HF allenai/olmOCR-bench
  subset_tests/*.jsonl               # filtered unit tests
  candidates/<tool>/*_pg*_repeat1.md
  scores_*.json
  comparison.json
```

## Commands

```bash
# 1) Parse with shipped product path
uv run python scripts/olmocr_bench_parse.py \
  --pdfs-root $SCRATCH/olmocr_bench/bench_data/pdfs \
  --pdf-list $SCRATCH/olmocr_bench/subset_pdfs.txt \
  --out $SCRATCH/olmocr_bench/candidates/finreportparser \
  --profile balanced --parse-method auto --reading-order columns

# 2) Baselines (pymupdf always; marker if marker-pdf installed)
uv run python scripts/olmocr_bench_baselines.py \
  --pdfs-root $SCRATCH/olmocr_bench/bench_data/pdfs \
  --pdf-list $SCRATCH/olmocr_bench/subset_pdfs.txt \
  --out-root $SCRATCH/olmocr_bench/candidates \
  --backends pymupdf,marker,mineru

# 3) Score with official test classes (katex stubbed if no Playwright browser)
export OLMOCR_SRC=/path/to/allenai/olmocr
uv run python scripts/olmocr_bench_score.py \
  --tests-dir $SCRATCH/olmocr_bench/subset_tests \
  --candidates-root $SCRATCH/olmocr_bench/candidates \
  --olmocr-src $OLMOCR_SRC \
  --out $SCRATCH/olmocr_bench/scores.json
```

## Scoring notes

- **Overall** = macro average of per-jsonl pass rates (same as allenai `benchmark.py`).
- Whitespace-only markdown is **not** awarded free PRESENT passes (rapidfuzz
  `partial_ratio` vs `" "` otherwise scores 100).
- Math tests use normalized LaTeX string compare when KaTeX/Playwright is unavailable.

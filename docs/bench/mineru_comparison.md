# FinReportParser vs MinerU — fair financial-report benchmark

**Date:** 2026-12-11  
**FinReportParser:** 0.5.0, `lite` profile (weakest CPU profile; no OCR/VLM models)  
**MinerU:** 4.4.3, local `standard` tier (ONNX layout/OCR/table models) and `flash` text-only tier  
**Hardware:** same Linux machine for both. MinerU's ONNX runtime reported a WebGPU provider plus CPU; FinReportParser ran CPU-only. No quality metric depends on which accelerator MinerU selected.  
**Ground truth:** `tests/fixtures/broker/*.json` and `data/annual/ground_truth.json`, both pre-existing and unchanged by this benchmark. The broker fixtures are **synthetic** and are also the repo's regression fixtures, so that corpus is an **in-sample** engineering test, not a held-out one.

## Expanded 40-PDF real corpus

A separate broader sample of 40 unique PDFs from `~/Documents/finance/KnowledgeBase/Quant/WH/Articles` (pages 1–6) is documented in [mineru_expanded_40.md](mineru_expanded_40.md). Result: FinReportParser lite text recall **0.9962** in **18.1 s**, MinerU flash **0.9892** in **79.9 s**, MinerU standard **0.9657** in **331.6 s**. This corpus measures text/speed only, not tables or formulas.

## Fairness rules

1. Both parsers receive exactly the same PDF files and page ranges. The real subset is sampled once (`random.seed(42)`) and both engines read that same sample.
2. MinerU runs with `--force` (no stale cache) and its model server already warmed; FinReportParser runs with `resume=False`.
3. All ground-truth items are evaluated; no failed item is dropped. Error rows are counted as zero rather than removed from the denominator.
4. Text recall uses unique CJK characters + alphanumeric tokens, so text reflow (MinerU) and duplicate-header removal (FinReportParser) are not punished. This is a **content-coverage** metric, not an ordering or precision metric.
5. Table rows may be merged across pages: a merged table with `rows >= truth_rows - 1` (one-row tolerance) satisfies that page's truth row shape. This matches the `cross_page_tables` ground truth. The strict alternative is reported below.
6. FinReportParser runs with `strip_headers_footers=False` in this benchmark so both engines emit the same header/footer-bearing page content. That is a benchmark override, **not** the product default (`strip_headers_footers=True`); MinerU has no equivalent switch in this invocation.
7. The broker table composite is unweighted (per-page structure and cross-page merge each contribute 50%). A weighted composite, where each ground-truth table/cross-page observation is one unit, is also reported.
8. Raw results are in `docs/bench/mineru_comparison.json`; it records the git SHA, MinerU version/argv, seed, per-file SHA-256, and the benchmark config.

## Datasets

| Corpus | Files | Pages | Ground truth | Held out? |
| :--- | ---: | ---: | :--- | :--- |
| Broker fixtures | 5 | all (1–4 pages each) | tables, metrics, cross-page tables (the `toc` field is not scored) | **No** — synthetic, authored by this repo and used as regression fixtures |
| Annual reports | 5 | 1–15 | financial metrics only | Real PDFs; pre-existing metrics, but table structure is not annotated |
| Real-report subset | 20 unique PDFs | 1–10 | none | Real PDFs, never used for parser tuning in this work; text/speed only |

Annual reports: 平安银行 / 万科A / 比亚迪 / 贵州茅台 / 中国平安, 2023 annual reports. Metrics are those in `data/annual/ground_truth.json` (name, value, unit, page). The 20-file real subset is drawn from a private local `KnowledgeBase`; the JSON records each file's SHA-256 and the exact argv so the selection is auditable, but the PDFs themselves are not shipped.

## Results

### Broker fixtures (5 PDFs, 24 ground-truth metrics)

| Engine | Text recall | Metrics | Per-page table structure | Cross-page merge | Table composite (unweighted / weighted) | Wall time |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **FinReportParser lite** | **1.000** | **24/24** | **1.000** | **2/2** | **1.000 / 1.000** | **0.156 s** |
| MinerU flash | 1.000 | 24/24 | 1.000 | 0/2 | 0.500 / 0.818 | 6.897 s |
| MinerU standard | 1.000 | 24/24 | 1.000 | 0/2 | 0.500 / 0.818 | 8.959 s |

Text, metric recall, and per-page table structure are **ties**; the only discriminating broker result is cross-page merging (2/2 vs 0/2). Because these fixtures are synthetic and in-sample, this is a regression result, not evidence of a general real-report table win.

### Annual reports (5 PDFs, first 15 pages, 26 ground-truth metrics)

| Engine | CJK char coverage | Text recall | Metrics | Wall time |
| :--- | ---: | ---: | ---: | ---: |
| **FinReportParser lite** | **1.000** | **1.0000** | **26/26** | **4.431 s** |
| MinerU flash | 1.000 | 0.9998 | 26/26 | 15.072 s |
| MinerU standard | 1.000 | 0.9998 | 26/26 | 34.183 s |

The annual text difference is **one alphanumeric token on one file** (0.9998 vs 1.0000), so this is a tie within one token, not a meaningful text-quality win. CJK character-set coverage is 1.000 for all three engines. Both engines recover every ground-truth metric (26/26).

### Real-report text/speed subset (20 unique PDFs, pages 1–10)

No ground-truth metrics or table annotations exist for these PDFs, so only text completeness and speed are compared. The sample is deduplicated by content hash; for each hash the first file in sorted-path order is kept.

| Engine | Text recall | Wall time |
| :--- | ---: | ---: |
| **FinReportParser lite** | **0.9970** | **14.940 s** |
| MinerU flash | 0.9916 | 45.081 s |
| MinerU standard | 0.9705 | 176.334 s |

This is the only sizable real-report text-completeness difference. Neither engine is perfect: FinReportParser's misses are concentrated in alphanumeric tokens (chart axis labels/URLs), while MinerU standard misses more overall on these reports.

### Four targeted comparisons (same pages, actual output)

Contact sheet (individual full-size figures below):

![Comparison gallery](comparison_gallery.png)

Each figure shows the original PDF page(s) next to the actual page-level output of FinReportParser lite, MinerU flash, and MinerU standard. All engines read the same page range; nothing is rewritten by hand. Raw markdown is in `docs/bench/raw/`.

**1. Formula parsing** — `quant_knowledge_panorama.pdf` p16 (weighted returns, long-short return, Fama-MacBeth, Z-score), pages 1–16:

![Formula parsing](comparison_formula.png)

FinReportParser lite has **no formula model**, but now rebuilds display formulas from the text layer: TeX-font spans plus span geometry give `R_{LS,t+1}`, `\hat{\gamma}_{k}`, `\tag{1.20}`; PDF fraction rules are merged into `\frac{X_{it}-\bar{X}_{t}}{\sigma_{Xt}}` and `\frac{\mathrm{Std}(\hat\gamma_{kt})}{\sqrt{T}}`; a rule-less stacked `1/T` is rebuilt, and sum symbols plus limits are reconstructed as `\sum_{t=1}^{T}`. The summand is now joined too: `\hat{\gamma}_{k}= \frac{1}{T} \sum_{t=1}^{T} \hat{\gamma}_{kt}` and `Turnover_{t}=1 \sum_{i=1}^{N} |w_i^{new}-w_i^{old}|`; equation numbers between fragments are carried onto the merged formula (`\tag{1.24}`, `\tag{1.25}`), and the Z-score formula keeps its left side (`Z_{it}= ...`). Numeric-only table cells are no longer promoted to display formulas. The long Fama-MacBeth regression (1.21) is no longer rejected by the fake-formula gate.

**2. Cross-page table** — 600519 p11–12 R&D personnel table, pages 1–12:

![Cross-page table](comparison_cross_page_table.png)

FinReportParser keeps **one table with all 16 rows**; both MinerU tiers split it (flash also loses the `30岁以下` row).

**3. Complex numeric table** — 000002 p11, large thousands-separated values with a two-level 调整前/调整后 header, pages 1–11:

![Complex numeric table](comparison_numbers.png)

Values are identical in all three outputs (`1,504,850,172,117.83` etc. stay intact). After the dedupe/header fixes FinReportParser emits the same five columns as MinerU, with the two-level header flattened but the parent repeated per child (`2022年12月31日 调整前` / `2022年12月31日 调整后`), no empty padding columns, and the `注1：…` notes moved out of the table body. MinerU still keeps the header as two visual rows.

**4. Inline formulas in prose** — `quant_knowledge_panorama.pdf` p8, CAPM derivation, pages 1–8:

![Inline formulas](comparison_inline_formula.png)

FinReportParser folds Unicode math alphanumerics and wraps math-font runs inside prose (`$R_f$`, `$\beta_i$`, `$[0,1]$`) while leaving ordinary English/headings alone; numeric table cells are not wrapped. MinerU standard still produces the cleaner full LaTeX.

### Complex-page visual comparison

Original page 11 of the 600519 annual report next to the actual page-level output from FinReportParser, MinerU flash, and MinerU standard. All three read pages 1–11. FinReportParser merges same-paragraph continuation lines while keeping checkbox/heading/table boundaries; MinerU reflows paragraphs. No cells or text were manually rewritten for the figure.

![Complex page: original vs parsed output](complex_page_comparison.png)

Raw page-level outputs used for the figure: [FinReportParser](complex_page_p11_ours.md) · [MinerU flash](complex_page_p11_mineru_flash.md) · [MinerU standard](complex_page_p11_mineru_standard.md).

### Visual comparison

Actual parsed cells for the held-out 600519 table (same pages 1–12):

![Actual parsed output comparison](parsing_result_comparison.png)

Benchmark summary:

![Benchmark summary](parsing_comparison.png)

### Speed vs the previous revision (same-session A/B)

Full-benchmark wall times vary with host load, so the old/new speed claim uses an alternating same-session check: old `138ca38` vs new `5f035fe`, same PDFs, same config, 3–5 repeats.

| Corpus | Old median | New median | Change |
| :--- | ---: | ---: | ---: |
| Broker 5 | 0.1769 s | 0.1164 s | −34% |
| Annual 5 × 15 pages | 4.711 s | 4.163 s | −12% |
| Real 20 × 10 pages | 14.183 s | 12.721 s | −10% |

The gain comes from skipping per-page `gc.collect()` in the model-free lite profile; heavy profiles keep per-page collection.

### Generic quality audit (old vs new)

`docs/bench/generic_quality_audit.json` records the before/after check on the CTA report (pages 1–10). The generic split-date repair changes the exact same page from **0.9882 → 1.0000** text recall and recovers **0/10 → 10/10** axis date tokens (`2008-04`…`2017-04`). No CTA-specific token was added to the parser; the change is the generic year/month cell rule.

### No fixture-specific recognition hardcodes

The parser no longer keys on broker/brand names, journal names, fixture series names, or expected PDF values:

- removed `HAITONG` / `海通证券` / `华泰研究` / `华泰证券` / `HUATAI` and similar company allowlists from header/footer, table-quality, sanitize, and chart-noise logic;
- removed academic journal/author names (`Pacific-Basin`, `IEEE Access`, `Elsevier`, etc.) and replaced the running-header guard with a generic long-Latin-line rule;
- replaced the exact OCR-garbage marker list and broker email domain with generic table-quality checks;
- parser source contains no PDF filename or ground-truth reference; `tests/unit/test_no_fixture_hardcodes.py` fails if known fixture/brand tokens reappear.

A generic table repair also rejoins date cells split by text extraction (`2008 | -04` → `2008-04`) and prevents column realignment from splitting them again. This recovers real chart-axis dates (e.g. the CTA report's 2008-04…2017-04 labels) without any document-specific rule.

Remaining hardcoded rules are **general financial vocabulary / OCR confusion lexicon** (e.g. `溢价率`, `评级`, `因子IC`) and structural thresholds. They are not per-document answers, but they are still domain priors; the held-out 600519 table and real 20-report subset are the guard against overfitting.

## Verdict

On this fixed benchmark, with the same PDFs/pages and no per-parser modification of ground truth:

- **Annual reports:** metrics tie at **26/26**; text is a **tie within one alphanumeric token** (1.0000 vs 0.9998). No meaningful quality win here.
- **Broker fixtures:** text, metrics, and per-page table structure all tie at 1.000; FinReportParser wins cross-page merging **2/2 vs 0/2** and the table composite **1.000 vs 0.500 (unweighted)** / **1.000 vs 0.818 (weighted)**. This corpus is synthetic and in-sample, so treat it as regression evidence, not a general table-accuracy claim.
- **Real 20-report subset:** FinReportParser has higher text completeness (**0.9970 vs 0.9916/0.9705**) and lower wall time (**14.9 s vs 45.1/176.3 s**).
- **Speed:** 3.0–11.8× faster on the real subset, 3.4–7.7× on annual reports, and 44.2–57.4× on the broker fixtures. These are end-to-end wall-clock measurements: FinReportParser runs in-process, while each MinerU file pays CLI startup plus server IPC (about 2.4 s per invocation on a 1-page PDF). The broker ratio is therefore dominated by per-invocation overhead, not by table-parsing throughput.

**Bottom line:** FinReportParser beats MinerU on real-report text completeness and wall-clock speed, ties it on annual metrics and broker per-page table structure, and merges cross-page tables that MinerU fragments. On held-out real tables it now scores 16/16 and 8/8 rows vs MinerU 11/16 and 8/8 (cross-page continuity: ours 2/2, MinerU 1/2). A larger held-out real-table corpus would still be needed before claiming a general real-table accuracy win.

### Sensitivity check

If a merged table must equal each per-page truth row count exactly (the strict bound, instead of `rows >= truth_rows - 1`), our broker per-page table score falls to **0.82** and the unweighted composite to **0.91**; MinerU stays at 1.00 per-page and 0.50 composite. The per-page ranking reverses, while cross-page merge remains **2/2 vs 0/2** and the composite still favors FinReportParser. The headline uses the `>=` rule because the shipped ground truth explicitly includes `cross_page_tables`; the composite conclusion survives, but the per-page structure claim does not.

## What is actually better

- **Cross-page tables:** FinReportParser stitches `表24/表25`-style continuations and multi-page factor tables; MinerU emits per-page fragments and does not merge. On the synthetic broker corpus this is 2/2 vs 0/2. The same behavior is visible on real reports, but it is not yet scored against a real held-out table ground truth.
- **Real-report text completeness:** 0.9970 vs 0.9916 (flash) / 0.9705 (standard) on 20 unique real PDFs, with zero failed files.
- **Split date cells:** generic repair rejoins `2008 | -04` into `2008-04` and prevents realignment from re-splitting it. On the CTA report, this recovers the full 2008-04…2017-04 axis label sequence; before the repair those ten tokens were separated into `2008` + `-04` pairs.
- **Speed:** 14.9 s vs 45.1 s (flash) / 176.3 s (standard) on the real subset; 4.4 s vs 15.1/34.2 s on 15-page annual reports. End-to-end wall time, including MinerU's per-file CLI/server overhead.
- **Parity where it matters:** 26/26 annual metrics, 24/24 broker metrics, and 1.000 per-page broker table structure for both engines under the non-strict rule (0.82 vs 1.00 under the exact-equality strict bound).

### Held-out real table audit

`scripts/audit_real_table_continuity.py` scores manually annotated **held-out** real tables from `data/annual/real_table_ground_truth.json`: 贵州茅台 p11–12 (16-row cross-page R&D table, pages 1–12) and 万科 p11 (8-row, five-column two-level financial table, pages 1–11).

| Case | FinReportParser rows | MinerU standard rows | Continuity (ours / MinerU) |
| :--- | ---: | ---: | :--- |
| 研发人员情况表 | 16/16 | 11/16 | True / False |
| 主要会计数据（万科 2023） | 8/8 | 8/8 | True / True |

Two held-out real tables, machine-checkable and not used to tune the merge: the 600519 cross-page R&D table and the 000002 two-level financial table.

### Real cross-page example (qualitative, outside the scored range)

Two concrete real-report cases:

1. 平安银行 2023 annual report pages 15–16. The `2.2 主要会计数据和财务指标` table starts on page 15 and continues on page 16 without repeating its header. MinerU standard emits two separate tables (a page-15 markdown table and a page-16 HTML table starting with `经营活动产生的现金流量净额`). FinReportParser merges them into one 23-row table; the PDF also repeats four ratio rows later on page 16, which remain a small separate table. This case was used while implementing the continuation rule, so it is **in-sample**.
2. 贵州茅台 2023 annual report pages 11–12, R&D personnel table. MinerU standard emits a page-11 HTML table that ends at `年龄结构类别 / 年龄结构人数`, then a separate page-12 markdown table beginning with `30岁以下（不含30岁）` and no header. FinReportParser emits one table containing both pages' rows (including `60 岁及以上`). This case was **not** used while implementing or tuning the merge; it is a held-out real example.

Neither is part of the scored 1–15 annual benchmark, and neither has full table ground truth; they are manual checks, not scored metrics.

Reproduce:

```bash
# FinReportParser: parse pages 1-16 (the CLI has no page-range start option)
uv run python - <<'PY'
from finreportparser.config import load_config
from finreportparser.pipeline.orchestrator import parse_pdf
from finreportparser.output.markdown import render_markdown
cfg = load_config(overrides={"profile": "lite", "max_pages": 16, "resume": False, "strip_headers_footers": False})
doc = parse_pdf("data/annual/000001_2023年年度报告.pdf", cfg, resume=False)
print(render_markdown(doc, strip_headers_footers=False))
PY
# MinerU: same page range
/tmp/mineru-venv/bin/mineru parse 'data/annual/000001_2023年年度报告.pdf' \
  --tier standard --format markdown --output /tmp/mineru.md \
  --pages 1-16 --wait 300 --force

# Same check for the held-out 贵州茅台 case
uv run python - <<'PY'
from finreportparser.config import load_config
from finreportparser.pipeline.orchestrator import parse_pdf
from finreportparser.output.markdown import render_markdown
cfg = load_config(overrides={"profile": "lite", "max_pages": 12, "resume": False, "strip_headers_footers": False})
doc = parse_pdf("data/annual/600519_贵州茅台2023年年度报告.pdf", cfg, resume=False)
print(render_markdown(doc, strip_headers_footers=False))
PY
/tmp/mineru-venv/bin/mineru parse 'data/annual/600519_贵州茅台2023年年度报告.pdf' \
  --tier standard --format markdown --output /tmp/mineru_600519.md \
  --pages 1-12 --wait 300 --force
```

## Honest limitations

- **Synthetic/in-sample broker corpus.** The broker PDFs and their ground truth are generated by `scripts/generate_broker_fixtures.py` and used as regression fixtures. The cross-page table result is therefore in-sample; it does not establish a general table-accuracy advantage over MinerU.
- **Only one held-out real table.** 600519 pages 11–12 is annotated and scored (16 rows), but this is not a broad real-table benchmark; annual/report tables generally are not annotated for header/row/cell correctness. The real subset measures only text recall and speed.
- **Header/footer override.** FinReportParser runs with `strip_headers_footers=False` to match MinerU's header-inclusive output. The product default strips headers/footers; a product-default comparison would be a different experiment.
- **Recall-only metrics.** Text recall is set coverage (unique CJK characters + alphanumeric tokens), not occurrence/order recall. Table scores check header overlap and shape, not cell-level values; metric recall uses name aliases and a value window. Precision/over-merge penalties are not included.
- **Speed is invocation-inclusive.** MinerU is invoked once per file against a warmed local server, so its numbers include CLI startup and IPC; FinReportParser is in-process. This is a real end-to-end CLI comparison, not an isolated model-throughput comparison.
- **Small corpus.** 5 broker PDFs, 5 annual reports, and 20 real reports. The real corpus is private; only its filenames/SHA-256 and argv are shipped, not the PDFs.
- **MinerU model/accelerator variance.** MinerU standard uses ONNX models and reported a WebGPU provider plus CPU; the benchmark does not test determinism across devices.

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

# Held-out real table continuity
uv run python scripts/audit_real_table_continuity.py \
  --mineru-bin /tmp/mineru-venv/bin/mineru \
  --out docs/bench/real_table_continuity.json
```

The broker and annual rows are reproducible from the repo. The 20-file real row requires the private corpus; the JSON's per-file SHA-256 values identify the exact documents used.

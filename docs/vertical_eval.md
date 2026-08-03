# Vertical evaluation (Chinese financial research PDFs)

This project optimizes for **Chinese financial research / broker report PDFs**
(digital text layer first; OCR/structure/VLM optional). “Good” for this vertical
means:

1. **Crash-free** parse on offline fixtures.
2. **Tables recovered** on digital/broker samples that contain tabular content
   (at least one GFM `TABLE` block under `lite` without GPU).
3. **Readable markdown/JSON** via the shipped CLI / `parse_pdf` entry.

## Run the harness

From the repository root (package on `PYTHONPATH` via `uv run` or `pip install -e .`):

```bash
uv sync --extra dev
uv run python scripts/eval_vertical.py --profiles lite,balanced --out ./output/vertical_eval
```

Outputs:

| File | Content |
| :--- | :--- |
| `output/vertical_eval/vertical_metrics.json` | Machine-readable per-PDF metrics |
| `output/vertical_eval/vertical_summary.md` | Human-readable pass/fail table |
| `output/vertical_eval/<profile>/<stem>/` | Parse artifacts (md/json cache) |

### Metric schema (`vertical_metrics.json`)

Each result row includes:

- `pdf`, `profile`, `ok`, `crash`, `vertical_pass`
- `pages`, `n_tables`, `n_charts`, `chars`
- `mean_table_score`, `max_table_score` (from shipped `score_table`)
- `expects_tables` / `blank` (fixture policy)
- `elapsed_s`, `error` (if any)

**Pass rules**

| Fixture class | Pass if |
| :--- | :--- |
| Blank (`sample_blank.pdf`) | ≥1 page, no crash (0 tables OK) |
| Table-bearing (`sample_digital`, all `broker_*.pdf`) | no crash, `n_tables ≥ 1`, `chars > 0` |
| Other samples (e.g. English short text) | no crash, `pages ≥ 1`, `chars > 0` |

## Fixture corpus

| Path | Role |
| :--- | :--- |
| `tests/fixtures/sample_digital.pdf` | Chinese digital table PDF |
| `tests/fixtures/sample_english.pdf` | English prose smoke |
| `tests/fixtures/sample_blank.pdf` | Empty page |
| `tests/fixtures/broker/broker_0{1..5}.pdf` | Synthetic broker pages + `.json` ground truth |

## pytest gates

```bash
# Vertical eval integration (offline, no paddle)
uv run pytest tests/integration/test_vertical_eval.py -q

# Quality / table / router regressions
uv run pytest tests/unit/test_table_repair.py tests/unit/test_pdf_text.py \
  tests/unit/test_quality_gate.py tests/unit/test_page_router.py -q
```

## CLI smoke

```bash
uv run finreportparser parse tests/fixtures/sample_digital.pdf \
  --profile lite --out ./output/cli_smoke --no-resume
```

Expect markdown containing financial table tokens such as `营业收入` / `归母` / year headers.

## Large corpus (per-document ground truth)

For scale (≥200 Chinese + ≥200 English), accuracy is measured **document by document**
against each PDF’s gold tokens — not crash/table-presence alone.

```bash
# Build corpus with sidecar .gold.json per PDF
uv run python scripts/generate_eval_corpus.py --out ./data/eval_corpus --zh 200 --en 200

# Parse each PDF via load_config + parse_pdf; compare output text to gold
uv run python scripts/eval_large_corpus.py \
  --corpus ./data/eval_corpus --profile lite --out ./output/large_eval
```

| File | Content |
| :--- | :--- |
| `per_document_scores.csv` | One row per article: `doc_match`, `token_recall`, misses |
| `large_eval_metrics.json` | Aggregate accuracy + fail names |
| `large_eval_summary.md` | Human summary |

**Pass rule (strict):** every `required_tokens` entry appears in the parse blob
(whitespace-normalized), and `must_have_table` implies ≥1 table block.

See `docs/bench/large_eval_summary.md` for the latest offline run numbers.

## Non-goals of this eval

- English academic PDF leaderboards
- Full OCR/VLM quality matrix (optional; see `tests/integration/test_paddle_real.py`)
- Training or model fine-tuning

## Large corpus (≥200 zh + ≥200 en)

```bash
uv run python scripts/generate_eval_corpus.py --out data/eval_corpus --zh 200 --en 200
uv run python scripts/eval_large_corpus.py --corpus data/eval_corpus --profile lite --out output/large_eval --workers 2
```

Accuracy = `vertical_pass / non_blank` with expects_table ⇒ n_tables≥1. Target ≥99.99%.

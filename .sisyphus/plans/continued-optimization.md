# FinReportParser Continued Optimization

## TL;DR

> **Quick Summary**: Continue optimizing FinReportParser after the completed T1-T16 wave: improve real broker PDF metric recall, validate table extraction on real PDFs with balanced/max-quality modes, fix the image-rendering performance hotspot, and clean up code quality.
>
> **Deliverables**:
> - Extended metric extraction for year-prefixed values, table-row values, and Chinese YoY verbs
> - Balanced/max-quality benchmark on real KnowledgeBase broker PDFs
> - Cross-page table merge and header-detection improvements
> - Render cache to avoid double `render_full_page` calls
> - Ruff config, lint fixes, and `print()` → `logging` migration in `batch/runner.py`
>
> **Estimated Effort**: Medium
> **Parallel Execution**: YES - 5 waves
> **Critical Path**: T0 → T17-T22 → T23-T24 → T25-T27 → T28-T29 → T30-T33 → F5-F8

---

## Context

### Original Request
User asked to "制定继续优化计划" after the T1-T16 improvement plan and KnowledgeBase real-PDF benchmark were completed.

### Interview Summary
**Key Discussions**:
- User priorities: A (metrics recall) → B (table structure recall on real PDFs) → C (performance hotspots) → D (code quality)
- Run balanced/max-quality benchmark on real KnowledgeBase PDFs: YES
- Success target: "better than current" (no hard numeric thresholds)
- Accept heuristic rules without model training: YES

**Research Findings**:
- Metrics extraction (`metrics.py:16-19`) only matches name-first patterns. Year-prefixed ("2025年：100.0亿元"), table-row, and Chinese YoY verbs ("增长15%") are not handled.
- Fast mode returning 0 table blocks is by design; balanced/max-quality on real PDFs has never been validated.
- Image-heavy PDFs show 0.69 s/page vs 0.02 s/page average due to double `render_full_page` calls at `orchestrator.py:96,115`.
- Code quality: 3 CI-blocking unused `paddleocr` imports, 11 `print()` statements in `batch/runner.py`, no ruff config.

### Metis Review
**Identified Gaps** (addressed in this plan):
- Must validate balanced/max-quality on 1 real PDF as a prerequisite (T0) before table-recall work.
- Must record baselines on real PDFs before optimization.
- Must cap `METRIC_NAMES` expansion and keep tEDS proxy formula frozen.
- Must keep PaddleOCR lazy-imported and not make it a hard dependency.
- Must define executable acceptance criteria for every task.
- Must avoid scope creep: no engine tuning, no YAML config behavior changes, no print migration outside `batch/runner.py`.

---

## Work Objectives

### Core Objective
Improve FinReportParser's real-world extraction accuracy and efficiency through targeted, no-model-training enhancements, while validating the existing balanced/max-quality pipeline on real broker PDFs for the first time.

### Concrete Deliverables
- `src/finreportparser/fusion/metrics.py` extended with year-prefix, table-row, and Chinese YoY verb support
- `tests/fixtures/golden_numbers.json` expanded with new regression cases
- `scripts/benchmark_kb_real.py` extended with `--mode balanced` and `--mode max_quality` (or a thin wrapper)
- `.sisyphus/evidence/kb-benchmark-balanced-report.json` and summary
- `src/finreportparser/fusion/tables_cross_page.py` improved merge logic and header detection
- `src/finreportparser/extract/pdf_images.py` / `pipeline/orchestrator.py` render cache
- `pyproject.toml` `[tool.ruff]` config, `batch/runner.py` logging, unused-import cleanup

### Definition of Done
- [ ] `pytest tests/ -x -q` → 300 passed, 2 skipped (no regression)
- [ ] `python scripts/benchmark_kb_real.py` fast mode → metric_count ≥ 25, mean_sec_per_page ≤ 0.055
- [ ] `python scripts/benchmark_kb_real.py --mode balanced` completes on all 10 KB PDFs without crash
- [ ] `ruff check src/finreportparser/` → 0 errors
- [ ] `grep -c "print(" src/finreportparser/batch/runner.py` → 0

### Must Have
- Real broker PDF metric recall improvement via regex/heuristics only
- Balanced/max-quality mode validation on real KnowledgeBase PDFs
- Render cache to fix double image rendering
- Ruff config and lint fixes
- No regression in existing 300 tests

### Must NOT Have (Guardrails)
- Model training or fine-tuning
- PaddlePaddle/PaddleOCR as a core dependency (must remain lazy/optional)
- Changes to `configs/*.yaml` mode behavior
- Changes to `compute_teds_proxy()` scoring formula
- `METRIC_NAMES` expansion by more than 10 entries without per-entry test cases
- `print()` migration outside `src/finreportparser/batch/runner.py`
- Full ruff rule set; only `F401` and `E501` initially

---

## Verification Strategy (MANDATORY)

> **ZERO HUMAN INTERVENTION** - ALL verification is agent-executed.

### Test Decision
- **Infrastructure exists**: YES (pytest, 300 tests, 2 skipped)
- **Automated tests**: Tests-after for each task
- **Framework**: pytest via `uv run pytest tests/ -x -q`
- **Agent-Executed QA**: Every task includes runnable commands with exact assertions and evidence paths.

### QA Policy
- **Frontend/UI**: N/A
- **CLI/Backend**: `Bash` (pytest, benchmark scripts, ruff, grep)
- **Evidence**: Saved to `.sisyphus/evidence/continued-opt-task-{N}-{scenario}.{ext}`

---

## Execution Strategy

### Parallel Execution Waves

```
Wave 0 (Prerequisite - must complete before B/perf):
├── T0: Baseline capture + dependency validation
│         (real-PDF balanced smoke, record baselines)

Wave 1 (Priority A - Metrics recall, MAX PARALLEL):
├── T17: Year-prefixed metric extraction
├── T18: Table-row metric extraction
├── T19: Chinese YoY verb + sign handling
├── T20: Edge-case metrics (parenthetical, ranges, currency)
├── T21: Golden-file regression expansion
└── T22: KB fast benchmark re-run and metric improvement verification

Wave 2 (Priority B - Table recall on real PDFs, gated on T0):
├── T23: Extend KB benchmark script with balanced/max-quality modes
├── T24: Run balanced/max-quality on real KB PDFs and record baselines
├── T25: Fix cross-page table merge column-mismatch handling
├── T26: Improve table header detection beyond row-0 assumption
└── T27: Handle colspan/rowspan in HTML-to-GFM conversion

Wave 3 (Priority C - Performance):
├── T28: Cache render_full_page to avoid double rendering
└── T29: Short-circuit image rendering for blank/image-only pages

Wave 4 (Priority D - Code quality):
├── T30: Remove 3 unused paddleocr imports
├── T31: Add ruff config to pyproject.toml
├── T32: Replace print() with logging in batch/runner.py
└── T33: Run ruff check and fix remaining issues

Wave FINAL (After ALL implementation tasks):
├── F5: Plan compliance audit (oracle)
├── F6: Code quality review (unspecified-high)
├── F7: Real manual QA regression (unspecified-high)
└── F8: Scope fidelity check (deep)
-> Present results -> Get explicit user okay

Critical Path: T0 → T17-T22 → T23-T24 → T25-T27 → T28-T29 → T30-T33 → F5-F8
Parallel Speedup: ~60% faster than sequential
Max Concurrent: 6 (Wave 1)
```

### Dependency Matrix

| Task | Depends On | Blocks |
|------|------------|--------|
| T0 | - | T23, T24, T25-T27, T28-T29 |
| T17 | - | T21, T22 |
| T18 | - | T21, T22 |
| T19 | - | T21, T22 |
| T20 | - | T21, T22 |
| T21 | T17-T20 | T22 |
| T22 | T21 | F5-F8 |
| T23 | T0 | T24 |
| T24 | T23 | T25-T27, F5-F8 |
| T25 | T0 | T24, F5-F8 |
| T26 | T0 | T24, F5-F8 |
| T27 | T0 | T24, F5-F8 |
| T28 | T0 | T29, F5-F8 |
| T29 | T28 | F5-F8 |
| T30 | - | T33, F5-F8 |
| T31 | - | T33, F5-F8 |
| T32 | - | T33, F5-F8 |
| T33 | T30-T32 | F5-F8 |
| F5-F8 | T22, T24, T27, T29, T33 | - |

---

## TODOs

- [x] T0. **Baseline capture + dependency validation**

  **What to do**:
  - Run `uv run python scripts/benchmark_kb_real.py --mode fast` to record the current fast-mode baseline (metrics, s/page, success rate).
  - Attempt to run `uv run python scripts/benchmark_kb_real.py --mode balanced` on a single real KB PDF. If it crashes or dependencies are missing, capture the exact error and install the minimal optional dependency set (`uv pip install paddlepaddle==3.2.0 ...` or `uv sync --extra mineru` as needed).
  - Record a `baseline-report.json` and `baseline-summary.txt` in `.sisyphus/evidence/`.

  **Must NOT do**:
  - Do not modify `benchmark_kb_real.py` behavior in this task (only run existing script or probe with `--mode` if it already supports it).
  - Do not install anything that becomes a core dependency.

  **Recommended Agent Profile**:
  - **Category**: `unspecified-high`
  - **Reason**: Cross-cutting baseline task requiring environment probing and multiple tools.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO (prerequisite for Wave 2/3)
  - **Parallel Group**: Wave 0
  - **Blocks**: T23, T24, T25-T27, T28-T29
  - **Blocked By**: None

  **References**:
  - `scripts/benchmark_kb_real.py` — existing benchmark script
  - `configs/default.yaml` — balanced mode config
  - `configs/max_quality.yaml` — max-quality mode config
  - `.sisyphus/evidence/kb-benchmark-summary.txt` — prior fast-mode results

  **Acceptance Criteria**:
  - [ ] Baseline JSON + summary written to `.sisyphus/evidence/continued-opt-baseline-*.json/txt`
  - [ ] Balanced mode on at least 1 real KB PDF either completes or produces a clear dependency error log
  - [ ] `uv run pytest tests/ -x -q` → 300 passed, 2 skipped

  **QA Scenarios**:
  ```
  Scenario: Fast baseline recorded
    Tool: Bash
    Preconditions: 10 KB PDFs listed in .sisyphus/evidence/kb-pdf-list.txt
    Steps:
      1. uv run python scripts/benchmark_kb_real.py --mode fast
      2. cat .sisyphus/evidence/kb-benchmark-summary.txt
    Expected Result: success_rate=100%, total_metrics=25, mean_sec_per_page<=0.055
    Evidence: .sisyphus/evidence/continued-opt-task-T0-fast-baseline.txt

  Scenario: Balanced dependency probe
    Tool: Bash
    Preconditions: PaddleOCR not necessarily installed
    Steps:
      1. uv run python scripts/benchmark_kb_real.py --mode balanced 2>&1 | head -50 || true
    Expected Result: Either completes or emits clear import error (e.g., "No module named 'paddle'")
    Evidence: .sisyphus/evidence/continued-opt-task-T0-balanced-probe.log
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-task-T0-fast-baseline.txt`
  - [ ] `.sisyphus/evidence/continued-opt-task-T0-balanced-probe.log`
  - [ ] `.sisyphus/evidence/continued-opt-baseline-report.json`
  - [ ] `.sisyphus/evidence/continued-opt-baseline-summary.txt`

  **Commit**: NO (baseline capture; commit later with first optimization task if files are committed, otherwise evidence-only)

- [x] T17. **Year-prefixed metric extraction**

  **What to do**:
  - Extend `METRIC_PATTERN` in `src/finreportparser/fusion/metrics.py` to optionally match a 4-digit year prefix before the metric name, e.g., `2025年：营业收入100.0亿元` or `2024年营业收入100.0亿元`.
  - Preserve existing name-first behavior for backward compatibility.
  - Add unit tests in `tests/unit/test_fusion.py` and regression cases in `tests/fixtures/golden_numbers.json`.

  **Must NOT do**:
  - Do not change the return type of `extract_metrics()` or `Metric` model.
  - Do not expand `METRIC_NAMES` beyond year-prefix handling.

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: Regex-only change with well-defined scope.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 1 (with T18, T19, T20)
  - **Blocks**: T21, T22
  - **Blocked By**: None

  **References**:
  - `src/finreportparser/fusion/metrics.py:16-19` — `METRIC_PATTERN`
  - `src/finreportparser/fusion/rules_numbers.py` — number parsing
  - `tests/unit/test_fusion.py` — existing metrics tests
  - `tests/fixtures/golden_numbers.json` — regression fixture format

  **Acceptance Criteria**:
  - [ ] `uv run pytest tests/unit/test_fusion.py -v` → 0 failures
  - [ ] New golden cases for year-prefix patterns added and passing
  - [ ] `uv run python -c "from finreportparser.fusion.metrics import extract_metrics; print(extract_metrics('2025年：营业收入100.0亿元'))"` returns metric with value 100.0

  **QA Scenarios**:
  ```
  Scenario: Year-prefix metric extracted
    Tool: Bash
    Preconditions: Year-prefix pattern implemented
    Steps:
      1. uv run python - <<'PY'
      from finreportparser.fusion.metrics import extract_metrics
      out = extract_metrics('2025年：营业收入100.0亿元，同比增长15.2%')
      assert any(m.name == '营收' and m.value == 100.0 for m in out)
      print('PASS')
      PY
    Expected Result: prints PASS
    Evidence: .sisyphus/evidence/continued-opt-task-T17-year-prefix.txt

  Scenario: Existing name-first behavior preserved
    Tool: Bash
    Steps:
      1. uv run pytest tests/unit/test_fusion.py -v -k "metric"
    Expected Result: all existing tests pass
    Evidence: .sisyphus/evidence/continued-opt-task-T17-regression.txt
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-task-T17-year-prefix.txt`
  - [ ] `.sisyphus/evidence/continued-opt-task-T17-regression.txt`

  **Commit**: YES
  - Message: `fix(metrics): support year-prefixed metric values`
  - Files: `src/finreportparser/fusion/metrics.py`, `tests/unit/test_fusion.py`, `tests/fixtures/golden_numbers.json`
  - Pre-commit: `uv run pytest tests/unit/test_fusion.py -v`

- [x] T18. **Table-row metric extraction**

  **What to do**:
  - Add a helper `extract_metrics_from_table()` in `src/finreportparser/fusion/metrics.py` (or new `metrics_table.py`) that parses markdown table rows where the left column is a metric name and the right column is a numeric value.
  - Wire it into the orchestrator so TABLE-typed blocks are also scanned for metrics, not just raw text blocks.
  - Add unit tests covering simple 2-column tables and tables with year columns.

  **Must NOT do**:
  - Do not change `types.py` Pydantic models.
  - Do not implement full table structure understanding; only metric-name/value row pairing.

  **Recommended Agent Profile**:
  - **Category**: `deep`
  - **Reason**: Touches orchestrator and requires careful parsing of markdown tables.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 1 (with T17, T19, T20)
  - **Blocks**: T21, T22
  - **Blocked By**: None

  **References**:
  - `src/finreportparser/fusion/metrics.py` — current extraction
  - `src/finreportparser/pipeline/orchestrator.py` — where `extract_metrics()` is called
  - `src/finreportparser/fusion/tables_cross_page.py` — markdown table handling
  - `tests/unit/test_fusion.py` — test patterns

  **Acceptance Criteria**:
  - [ ] `extract_metrics_from_table("| 营业收入 | 100.0亿元 | 80.0亿元 |\n| 归母净利润 | 12.3亿元 | 10.0亿元 |")` returns at least 4 metrics
  - [ ] Orchestrator calls table-row extractor for TABLE blocks
  - [ ] `uv run pytest tests/unit/test_fusion.py -v` → 0 failures

  **QA Scenarios**:
  ```
  Scenario: Table-row metrics extracted
    Tool: Bash
    Steps:
      1. uv run python - <<'PY'
      from finreportparser.fusion.metrics import extract_metrics_from_table
      out = extract_metrics_from_table("| 指标 | 2025年 | 2024年 |\n| 营业收入 | 100.0亿元 | 80.0亿元 |")
      assert len(out) >= 2
      print('PASS')
      PY
    Expected Result: prints PASS
    Evidence: .sisyphus/evidence/continued-opt-task-T18-table-row.txt

  Scenario: No regression on text-only metrics
    Tool: Bash
    Steps:
      1. uv run pytest tests/unit/test_fusion.py -v
    Expected Result: all pass
    Evidence: .sisyphus/evidence/continued-opt-task-T18-regression.txt
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-task-T18-table-row.txt`
  - [ ] `.sisyphus/evidence/continued-opt-task-T18-regression.txt`

  **Commit**: YES
  - Message: `feat(metrics): extract metrics from markdown table rows`
  - Files: `src/finreportparser/fusion/metrics.py`, `src/finreportparser/pipeline/orchestrator.py`, `tests/unit/test_fusion.py`
  - Pre-commit: `uv run pytest tests/unit/test_fusion.py -v`

- [x] T19. **Chinese YoY verb and `+` sign handling**

  **What to do**:
  - Extend `parse_numbers()` in `src/finreportparser/fusion/rules_numbers.py` to correctly parse `+15.2%` and associate it with YoY context when preceded by verbs like `增长`, `上升`, `增加`, `同比`.
  - Extend `extract_metrics()` YoY look-ahead/look-behind to include Chinese YoY verbs and the `+` sign.
  - Add golden-file cases for `增长15.2%`, `同比上升+10.0%`, `100.0亿元同比增长15.2%`.

  **Must NOT do**:
  - Do not change the `Metric` model shape.
  - Do not add new fields to `Metric` (e.g., storing verb text); only populate existing `yoy`/`qoq` fields.

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: Regex + small number-parser change.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 1 (with T17, T18, T20)
  - **Blocks**: T21, T22
  - **Blocked By**: None

  **References**:
  - `src/finreportparser/fusion/rules_numbers.py:7-10` — `NUMBER_PATTERN`
  - `src/finreportparser/fusion/metrics.py:38-44` — YoY look-ahead
  - `tests/fixtures/golden_numbers.json` — regression cases
  - `tests/unit/test_rules_numbers.py` — number parsing tests

  **Acceptance Criteria**:
  - [ ] `parse_numbers('增长15.2%')` returns value `15.2` with unit `%` and YoY context
  - [ ] `extract_metrics('营业收入100.0亿元，同比增长15.2%')` populates `yoy=15.2`
  - [ ] `extract_metrics('2025年营业收入100.0亿元同比+15.2%')` populates `yoy=15.2`
  - [ ] `uv run pytest tests/unit/test_rules_numbers.py tests/unit/test_fusion.py -v` → 0 failures

  **QA Scenarios**:
  ```
  Scenario: Chinese YoY verb parsed
    Tool: Bash
    Steps:
      1. uv run python - <<'PY'
      from finreportparser.fusion.metrics import extract_metrics
      out = extract_metrics('公司营收增长15.2%')
      assert out[0].yoy == 15.2
      print('PASS')
      PY
    Expected Result: prints PASS
    Evidence: .sisyphus/evidence/continued-opt-task-T19-yoy-verb.txt

  Scenario: Plus sign in YoY
    Tool: Bash
    Steps:
      1. uv run python - <<'PY'
      from finreportparser.fusion.metrics import extract_metrics
      out = extract_metrics('营业收入100.0亿元，同比+15.2%')
      assert out[0].value == 100.0 and out[0].yoy == 15.2
      print('PASS')
      PY
    Expected Result: prints PASS
    Evidence: .sisyphus/evidence/continued-opt-task-T19-plus-sign.txt
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-task-T19-yoy-verb.txt`
  - [ ] `.sisyphus/evidence/continued-opt-task-T19-plus-sign.txt`

  **Commit**: YES
  - Message: `fix(metrics): support Chinese YoY verbs and positive sign`
  - Files: `src/finreportparser/fusion/rules_numbers.py`, `src/finreportparser/fusion/metrics.py`, `tests/unit/test_rules_numbers.py`, `tests/unit/test_fusion.py`, `tests/fixtures/golden_numbers.json`
  - Pre-commit: `uv run pytest tests/unit/test_rules_numbers.py tests/unit/test_fusion.py -v`

- [x] T20. **Edge-case metric patterns (parenthetical, ranges, currency)**

  **What to do**:
  - Handle parenthetical YoY like `(+15.2%)` in `parse_numbers()` and `extract_metrics()`.
  - Handle metric ranges like `100-120亿元` gracefully (extract lower/upper or skip with warning, documented behavior).
  - Handle currency prefixes `¥100.0亿元` / `RMB100.0亿元` and fiscal-year prefixes `2024H1营业收入`.
  - Add golden-file cases for each supported pattern and tests in `test_fusion.py`.

  **Must NOT do**:
  - Do not add more than 10 new `METRIC_NAMES` entries.
  - Do not change the `Metric` model.

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: Regex edge-case work.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 1 (with T17-T19)
  - **Blocks**: T21, T22
  - **Blocked By**: None

  **References**:
  - `src/finreportparser/fusion/rules_numbers.py` — number parser
  - `src/finreportparser/fusion/metrics.py` — metric extractor
  - `tests/fixtures/golden_numbers.json` — regression format

  **Acceptance Criteria**:
  - [ ] `parse_numbers('(+15.2%)')` returns `15.2` with unit `%`
  - [ ] `extract_metrics('¥100.0亿元')` returns metric value `100.0`
  - [ ] `extract_metrics('2024H1营业收入100.0亿元')` returns metric value `100.0`
  - [ ] Range `100-120亿元` behavior is documented and tested (extract or skip)
  - [ ] `uv run pytest tests/unit/test_fusion.py tests/unit/test_rules_numbers.py -v` → 0 failures

  **QA Scenarios**:
  ```
  Scenario: Parenthetical YoY
    Tool: Bash
    Steps:
      1. uv run python - <<'PY'
      from finreportparser.fusion.metrics import extract_metrics
      out = extract_metrics('营业收入100.0亿元（同比+15.2%）')
      assert out[0].yoy == 15.2
      print('PASS')
      PY
    Expected Result: prints PASS
    Evidence: .sisyphus/evidence/continued-opt-task-T20-paren-yoy.txt

  Scenario: Currency prefix
    Tool: Bash
    Steps:
      1. uv run python - <<'PY'
      from finreportparser.fusion.metrics import extract_metrics
      out = extract_metrics('¥营业收入100.0亿元')
      assert out[0].value == 100.0
      print('PASS')
      PY
    Expected Result: prints PASS
    Evidence: .sisyphus/evidence/continued-opt-task-T20-currency.txt
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-task-T20-paren-yoy.txt`
  - [ ] `.sisyphus/evidence/continued-opt-task-T20-currency.txt`

  **Commit**: YES
  - Message: `fix(metrics): handle parenthetical YoY, ranges, and currency prefixes`
  - Files: `src/finreportparser/fusion/rules_numbers.py`, `src/finreportparser/fusion/metrics.py`, `tests/unit/test_fusion.py`, `tests/unit/test_rules_numbers.py`, `tests/fixtures/golden_numbers.json`
  - Pre-commit: `uv run pytest tests/unit/test_fusion.py tests/unit/test_rules_numbers.py -v`

- [x] T21. **Golden-file regression expansion**

  **What to do**:
  - Update `tests/fixtures/golden_numbers.json` to include new cases for T17-T20 patterns with both `expected_current` (pre-fix) and `expected_ideal` (post-fix) where applicable.
  - Ensure `tests/unit/test_rules_numbers.py` loads and validates these cases.
  - Add any missing test cases to `tests/unit/test_fusion.py` for metrics extracted from year-prefix, table-row, and YoY-verb patterns.

  **Must NOT do**:
  - Do not change the golden-file schema in a way that breaks existing tests.
  - Do not add cases without asserting both current and ideal behavior.

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: Test data and test wiring.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO (depends on T17-T20)
  - **Parallel Group**: Wave 1 - finalization
  - **Blocks**: T22
  - **Blocked By**: T17, T18, T19, T20

  **References**:
  - `tests/fixtures/golden_numbers.json` — regression fixture
  - `tests/unit/test_rules_numbers.py` — loader/validator
  - `tests/unit/test_fusion.py` — metrics tests
  - T17-T20 evidence files

  **Acceptance Criteria**:
  - [ ] At least 8 new golden cases covering T17-T20 patterns
  - [ ] `uv run pytest tests/unit/test_rules_numbers.py -v` → all golden cases pass
  - [ ] `uv run pytest tests/unit/test_fusion.py -v` → all new metric cases pass
  - [ ] `uv run pytest tests/ -x -q` → 300 passed, 2 skipped (no regression)

  **QA Scenarios**:
  ```
  Scenario: Golden file validates all new patterns
    Tool: Bash
    Steps:
      1. uv run pytest tests/unit/test_rules_numbers.py -v
    Expected Result: all golden cases pass, including new T17-T20 patterns
    Evidence: .sisyphus/evidence/continued-opt-task-T21-golden.txt
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-task-T21-golden.txt`

  **Commit**: YES (groups with T17-T20 if preferred, or separate)
  - Message: `test(metrics): expand golden regression for year-prefix, table-row, and YoY patterns`
  - Files: `tests/fixtures/golden_numbers.json`, `tests/unit/test_rules_numbers.py`, `tests/unit/test_fusion.py`
  - Pre-commit: `uv run pytest tests/unit/test_rules_numbers.py tests/unit/test_fusion.py -v`

- [x] T22. **KB fast benchmark re-run and metric improvement verification**

  **What to do**:
  - Re-run `uv run python scripts/benchmark_kb_real.py --mode fast` after T17-T21.
  - Compare new `metric_count` and `mean_sec_per_page` against the T0 baseline.
  - Save the improved report/summary to `.sisyphus/evidence/`.
  - If metric_count did not improve, diagnose which PDFs still yield 0 metrics and report findings.

  **Must NOT do**:
  - Do not change the benchmark scoring methodology.
  - Do not modify the 10 KB PDF list.

  **Recommended Agent Profile**:
  - **Category**: `unspecified-high`
  - **Reason**: Benchmark execution and analysis.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO (depends on T21)
  - **Parallel Group**: Wave 1 - verification
  - **Blocks**: F5-F8
  - **Blocked By**: T21

  **References**:
  - `scripts/benchmark_kb_real.py` — benchmark script
  - `.sisyphus/evidence/kb-benchmark-summary.txt` — prior fast-mode summary
  - `.sisyphus/evidence/continued-opt-baseline-summary.txt` — T0 baseline

  **Acceptance Criteria**:
  - [ ] `uv run python scripts/benchmark_kb_real.py --mode fast` completes with success_rate >= 80%
  - [ ] `metric_count >= 25` (current baseline) and ideally higher
  - [ ] `mean_sec_per_page <= 0.055` (no performance regression)
  - [ ] Evidence saved to `.sisyphus/evidence/continued-opt-task-T22-improved-report.json`

  **QA Scenarios**:
  ```
  Scenario: Fast benchmark shows metric improvement or no regression
    Tool: Bash
    Steps:
      1. uv run python scripts/benchmark_kb_real.py --mode fast
      2. cat .sisyphus/evidence/kb-benchmark-summary.txt
    Expected Result: success_rate >= 80%, total_metrics >= 25, mean_sec_per_page <= 0.055
    Evidence: .sisyphus/evidence/continued-opt-task-T22-improved-report.json
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-task-T22-improved-report.json`
  - [ ] `.sisyphus/evidence/continued-opt-task-T22-improved-summary.txt`

  **Commit**: NO (evidence-only task; commit previous tasks separately)

- [x] T23. **Extend KB benchmark script with balanced/max-quality modes**

  **What to do**:
  - Add `--mode` argument to `scripts/benchmark_kb_real.py` supporting `fast` (default), `balanced`, and `max_quality`.
  - Ensure the script uses the correct config for each mode (`load_config(overrides={"mode": mode, ...})`).
  - Keep output paths mode-specific to avoid cache collisions (e.g., `/tmp/opencode/kb-bench-out/{mode}/`).
  - Validate that the script still defaults to fast mode and produces identical output when run without `--mode`.

  **Must NOT do**:
  - Do not change the existing fast-mode output format or scoring.
  - Do not make PaddleOCR a required import at module level.

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: CLI flag and config wiring.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO (depends on T0 baseline)
  - **Parallel Group**: Wave 2 - foundation
  - **Blocks**: T24
  - **Blocked By**: T0

  **References**:
  - `scripts/benchmark_kb_real.py` — existing script
  - `src/finreportparser/config.py` — `load_config()` and mode handling
  - `configs/default.yaml` — balanced mode
  - `configs/max_quality.yaml` — max-quality mode

  **Acceptance Criteria**:
  - [ ] `uv run python scripts/benchmark_kb_real.py --mode fast` still works and produces identical output to baseline
  - [ ] `uv run python scripts/benchmark_kb_real.py --mode balanced` runs without argument errors
  - [ ] `uv run python scripts/benchmark_kb_real.py --mode max_quality` runs without argument errors
  - [ ] `uv run pytest tests/ -x -q` → 300 passed, 2 skipped

  **QA Scenarios**:
  ```
  Scenario: Fast mode unchanged
    Tool: Bash
    Steps:
      1. uv run python scripts/benchmark_kb_real.py --mode fast
      2. cat .sisyphus/evidence/kb-benchmark-summary.txt
    Expected Result: success_rate=100%, total_metrics=25
    Evidence: .sisyphus/evidence/continued-opt-task-T23-fast.txt

  Scenario: Balanced mode argument accepted
    Tool: Bash
    Steps:
      1. uv run python scripts/benchmark_kb_real.py --mode balanced --help 2>&1 | head -20
    Expected Result: help shows balanced option
    Evidence: .sisyphus/evidence/continued-opt-task-T23-arg.txt
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-task-T23-fast.txt`
  - [ ] `.sisyphus/evidence/continued-opt-task-T23-arg.txt`

  **Commit**: YES
  - Message: `feat(benchmark): add --mode flag for balanced and max_quality`
  - Files: `scripts/benchmark_kb_real.py`
  - Pre-commit: `uv run python scripts/benchmark_kb_real.py --mode fast`

- [ ] T24. **Run balanced/max-quality on real KB PDFs and record baselines**

  **What to do**:
  - Run `uv run python scripts/benchmark_kb_real.py --mode balanced` on all 10 KB PDFs.
  - If environment allows, also run `uv run python scripts/benchmark_kb_real.py --mode max_quality` on a subset (e.g., 3 PDFs) due to higher resource usage.
  - Record success rate, mean s/page, total metrics, total tables, total TOC entries in JSON and summary.
  - Save outputs to `.sisyphus/evidence/continued-opt-benchmark-balanced-report.json` and summary.

  **Must NOT do**:
  - Do not modify `compute_teds_proxy()` or scoring formula.
  - Do not run max_quality if it requires unavailable dependencies; document the blocker instead.

  **Recommended Agent Profile**:
  - **Category**: `unspecified-high`
  - **Reason**: Environment-dependent benchmark execution.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO (depends on T23)
  - **Parallel Group**: Wave 2 - validation
  - **Blocks**: T25-T27, F5-F8
  - **Blocked By**: T0, T23

  **References**:
  - `scripts/benchmark_kb_real.py` — updated benchmark script
  - `configs/default.yaml` — balanced config
  - `configs/max_quality.yaml` — max-quality config
  - `.sisyphus/evidence/kb-pdf-list.txt` — PDF list

  **Acceptance Criteria**:
  - [ ] Balanced mode completes on all 10 KB PDFs or produces clear dependency error log
  - [ ] Baseline JSON + summary saved to `.sisyphus/evidence/continued-opt-benchmark-balanced-report.json`
  - [ ] If max_quality runs, subset report saved to `.sisyphus/evidence/continued-opt-benchmark-maxquality-report.json`
  - [ ] No regression in fast mode

  **QA Scenarios**:
  ```
  Scenario: Balanced benchmark completes
    Tool: Bash
    Preconditions: PaddleOCR available (installed in T0 if needed)
    Steps:
      1. uv run python scripts/benchmark_kb_real.py --mode balanced
      2. cat .sisyphus/evidence/kb-benchmark-summary.txt
    Expected Result: success_rate >= 80%, total_tables >= 0, total_metrics >= 0
    Evidence: .sisyphus/evidence/continued-opt-benchmark-balanced-report.json
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-benchmark-balanced-report.json`
  - [ ] `.sisyphus/evidence/continued-opt-benchmark-balanced-summary.txt`
  - [ ] `.sisyphus/evidence/continued-opt-benchmark-maxquality-report.json` (if run)

  **Commit**: NO (evidence-only; dependencies installed in T0 if needed)

- [x] T25. **Fix cross-page table merge column-mismatch handling**

  **What to do**:
  - Modify `src/finreportparser/fusion/tables_cross_page.py` so column-count mismatch does not silently skip merges; instead, attempt header normalization/reconciliation or log a structured warning with page numbers.
  - Add unit tests covering 2-page and 3+ page table merges with header variations.
  - Ensure the merge loop terminates correctly for multi-page spans.

  **Must NOT do**:
  - Do not change the tEDS proxy scoring formula.
  - Do not rewrite the entire merge algorithm; focus on the column-mismatch branch.

  **Recommended Agent Profile**:
  - **Category**: `deep`
  - **Reason**: Algorithmic fix with edge cases.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES (after T0)
  - **Parallel Group**: Wave 2 (with T26, T27)
  - **Blocks**: T24, F5-F8
  - **Blocked By**: T0

  **References**:
  - `src/finreportparser/fusion/tables_cross_page.py:73-76` — column mismatch skip
  - `src/finreportparser/fusion/tables_cross_page.py:39` — while loop
  - `tests/unit/test_tables_cross_page.py` (if exists) or integration tests

  **Acceptance Criteria**:
  - [ ] Column-count mismatch no longer causes silent skip; merge succeeds when headers normalize to the same column count, or warning is structured
  - [ ] 3+ page table merge test passes
  - [ ] `uv run pytest tests/ -x -q` → 300 passed, 2 skipped

  **QA Scenarios**:
  ```
  Scenario: 3-page cross-page table merges
    Tool: Bash
    Steps:
      1. uv run pytest tests/ -v -k "cross_page" 2>&1 | head -50
    Expected Result: all cross-page tests pass
    Evidence: .sisyphus/evidence/continued-opt-task-T25-crosspage.txt
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-task-T25-crosspage.txt`

  **Commit**: YES
  - Message: `fix(tables): improve cross-page merge on column mismatch`
  - Files: `src/finreportparser/fusion/tables_cross_page.py`, `tests/unit/test_tables_cross_page.py` or `tests/integration/test_benchmark.py`
  - Pre-commit: `uv run pytest tests/ -v -k "cross_page"`

- [x] T26. **Improve table header detection beyond row-0 assumption**

  **What to do**:
  - Enhance `src/finreportparser/fusion/table_semantics.py` (or create a header-detection helper) to identify header rows by content (e.g., containing years, units, or metric names) rather than blindly assuming row 0 is the header.
  - Keep backward compatibility: if no semantic header is detected, fall back to row 0.
  - Add unit tests for tables with implicit headers and tables with multi-row headers.

  **Must NOT do**:
  - Do not change `types.py` Pydantic models.
  - Do not require model training or heavy ML dependencies.

  **Recommended Agent Profile**:
  - **Category**: `deep`
  - **Reason**: Heuristic semantic detection.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES (after T0)
  - **Parallel Group**: Wave 2 (with T25, T27)
  - **Blocks**: T24, F5-F8
  - **Blocked By**: T0

  **References**:
  - `src/finreportparser/fusion/table_semantics.py:182` — row-0 header assumption
  - `src/finreportparser/fusion/terms.py` — canonical terms for header matching
  - `tests/unit/test_table_semantics.py` (if exists)

  **Acceptance Criteria**:
  - [ ] Tables with non-row-0 headers are detected correctly in unit tests
  - [ ] Existing table semantics tests still pass
  - [ ] `uv run pytest tests/ -x -q` → 300 passed, 2 skipped

  **QA Scenarios**:
  ```
  Scenario: Implicit header detected
    Tool: Bash
    Steps:
      1. uv run pytest tests/ -v -k "table_semantic" 2>&1 | head -50
    Expected Result: header-detection tests pass
    Evidence: .sisyphus/evidence/continued-opt-task-T26-header.txt
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-task-T26-header.txt`

  **Commit**: YES
  - Message: `feat(tables): semantic header detection for markdown tables`
  - Files: `src/finreportparser/fusion/table_semantics.py`, `tests/unit/test_table_semantics.py`
  - Pre-commit: `uv run pytest tests/ -v -k "table_semantic"`

- [x] T27. **Handle colspan/rowspan in HTML-to-GFM conversion**

  **What to do**:
  - Improve `src/finreportparser/ocr/structure.py` `_html_table_to_gfm()` to preserve or reasonably represent `colspan` and `rowspan` attributes when converting Paddle/PP-Structure HTML tables to GFM markdown.
  - If full preservation is infeasible without model training, document the fallback (e.g., duplicate cell value, leave placeholder) and add tests.
  - Add unit tests with simple HTML containing colspan/rowspan.

  **Must NOT do**:
  - Do not change PP-Structure backend parameters.
  - Do not introduce new dependencies beyond standard library + existing ones.

  **Recommended Agent Profile**:
  - **Category**: `deep`
  - **Reason**: HTML parsing and table normalization.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES (after T0)
  - **Parallel Group**: Wave 2 (with T25, T26)
  - **Blocks**: T24, F5-F8
  - **Blocked By**: T0

  **References**:
  - `src/finreportparser/ocr/structure.py:77-103` — `_html_table_to_gfm()`
  - `tests/unit/test_ocr_structure.py` (if exists)
  - Existing HTML table samples in fixtures or tests

  **Acceptance Criteria**:
  - [ ] Colspan/rowspan HTML tables convert without crashing
  - [ ] Output GFM is deterministic and documented
  - [ ] Unit tests cover at least one colspan and one rowspan case
  - [ ] `uv run pytest tests/ -x -q` → 300 passed, 2 skipped

  **QA Scenarios**:
  ```
  Scenario: Colspan HTML converted to GFM
    Tool: Bash
    Steps:
      1. uv run pytest tests/ -v -k "colspan or rowspan" 2>&1 | head -50
    Expected Result: tests pass
    Evidence: .sisyphus/evidence/continued-opt-task-T27-colspan.txt
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-task-T27-colspan.txt`

  **Commit**: YES
  - Message: `fix(ocr): handle colspan and rowspan in HTML-to-GFM table conversion`
  - Files: `src/finreportparser/ocr/structure.py`, `tests/unit/test_ocr_structure.py`
  - Pre-commit: `uv run pytest tests/ -v -k "colspan or rowspan"`

- [ ] T28. **Cache render_full_page to avoid double rendering**

  **What to do**:
  - Modify `src/finreportparser/pipeline/orchestrator.py` so that when a page needs both OCR and structure extraction, `render_full_page()` is called once and the resulting bytes are reused.
  - Ensure the cache is scoped to the current page/process step and does not leak across pages.
  - Add a simple unit test or integration test that verifies `render_full_page` is called only once per page when both paths are active.

  **Must NOT do**:
  - Do not change the `render_full_page()` signature or behavior.
  - Do not cache across pages in a way that increases memory usage for batch processing.

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: Focused refactor with clear before/after timing.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO (after T0, depends on code path)
  - **Parallel Group**: Wave 3
  - **Blocks**: T29, F5-F8
  - **Blocked By**: T0

  **References**:
  - `src/finreportparser/pipeline/orchestrator.py:96,115` — double render calls
  - `src/finreportparser/extract/pdf_images.py:159-177` — `render_full_page()` implementation
  - `tests/unit/test_orchestrator.py` — orchestrator tests

  **Acceptance Criteria**:
  - [ ] `render_full_page` is called at most once per page when both `run_ocr` and `run_structure` are true
  - [ ] Image-heavy outlier PDF shows reduced per-page time (or at least no increase)
  - [ ] `uv run pytest tests/ -x -q` → 300 passed, 2 skipped
  - [ ] `mean_sec_per_page` from `scripts/benchmark_kb_real.py --mode fast` is ≤ current baseline

  **QA Scenarios**:
  ```
  Scenario: Render cache reduces calls
    Tool: Bash
    Steps:
      1. uv run pytest tests/ -v -k "orchestrator" 2>&1 | head -50
    Expected Result: orchestrator tests pass, including new render-cache test
    Evidence: .sisyphus/evidence/continued-opt-task-T28-cache.txt

  Scenario: Fast benchmark no regression
    Tool: Bash
    Steps:
      1. uv run python scripts/benchmark_kb_real.py --mode fast
      2. cat .sisyphus/evidence/kb-benchmark-summary.txt
    Expected Result: mean_sec_per_page <= 0.055
    Evidence: .sisyphus/evidence/continued-opt-task-T28-perf.txt
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-task-T28-cache.txt`
  - [ ] `.sisyphus/evidence/continued-opt-task-T28-perf.txt`

  **Commit**: YES
  - Message: `perf(orchestrator): cache render_full_page for OCR and structure reuse`
  - Files: `src/finreportparser/pipeline/orchestrator.py`, `tests/unit/test_orchestrator.py`
  - Pre-commit: `uv run pytest tests/ -v -k "orchestrator"`

- [ ] T29. **Short-circuit image rendering for blank/image-only pages**

  **What to do**:
  - In `src/finreportparser/pipeline/page_router.py` or `orchestrator.py`, add a fast path: if a page has no text and no images, skip rendering entirely; if it has images but no OCR/structure decision, skip rendering.
  - Add tests verifying that blank pages do not trigger `render_full_page`.
  - Ensure the short-circuit does not affect pages that legitimately need OCR/structure.

  **Must NOT do**:
  - Do not change PageClass classification logic.
  - Do not skip rendering for pages that have been classified as needing OCR or structure.

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: Conditional short-circuit logic.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO (depends on T28)
  - **Parallel Group**: Wave 3
  - **Blocks**: F5-F8
  - **Blocked By**: T0, T28

  **References**:
  - `src/finreportparser/pipeline/page_router.py` — page classification
  - `src/finreportparser/pipeline/orchestrator.py` — rendering decisions
  - `src/finreportparser/extract/pdf_images.py` — image extraction helpers
  - `tests/fixtures/sample_blank.pdf` — blank page fixture

  **Acceptance Criteria**:
  - [ ] Blank pages skip `render_full_page`
  - [ ] Non-blank pages needing OCR/structure still render correctly
  - [ ] `uv run pytest tests/ -x -q` → 300 passed, 2 skipped
  - [ ] Fast benchmark mean_sec_per_page ≤ baseline

  **QA Scenarios**:
  ```
  Scenario: Blank page skips rendering
    Tool: Bash
    Steps:
      1. uv run pytest tests/ -v -k "blank" 2>&1 | head -50
    Expected Result: blank-page tests pass
    Evidence: .sisyphus/evidence/continued-opt-task-T29-blank.txt
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-task-T29-blank.txt`

  **Commit**: YES
  - Message: `perf(orchestrator): skip rendering for blank pages`
  - Files: `src/finreportparser/pipeline/orchestrator.py`, `tests/unit/test_orchestrator.py`
  - Pre-commit: `uv run pytest tests/ -v -k "blank"`

- [ ] T30. **Remove unused paddleocr imports**

  **What to do**:
  - Remove the unused `paddleocr` imports at:
    - `src/finreportparser/fusion/quality.py:100`
    - `src/finreportparser/vlm/paddle_vl.py:9`
    - `tests/test_ocr_paddle.py:18`
  - Verify that removing these imports does not break tests or runtime behavior (they are unused, so safe).
  - Run `uv run ruff check src/finreportparser/ tests/` and confirm no F401 errors remain.

  **Must NOT do**:
  - Do not remove imports that are actually used (check `lsp_find_references` first).
  - Do not change lazy-import patterns in `ocr/paddle_ocr.py` or `ocr/structure.py`.

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: Simple import cleanup.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 4 (with T31, T32, T33)
  - **Blocks**: T33, F5-F8
  - **Blocked By**: None

  **References**:
  - `src/finreportparser/fusion/quality.py:100`
  - `src/finreportparser/vlm/paddle_vl.py:9`
  - `tests/test_ocr_paddle.py:18`
  - `src/finreportparser/ocr/paddle_ocr.py` — correct lazy-import pattern to preserve

  **Acceptance Criteria**:
  - [ ] `uv run ruff check src/finreportparser/ tests/` reports no F401 errors
  - [ ] `uv run pytest tests/ -x -q` → 300 passed, 2 skipped
  - [ ] `uv run python -c "import finreportparser; print('OK')"` succeeds

  **QA Scenarios**:
  ```
  Scenario: No unused paddleocr imports
    Tool: Bash
    Steps:
      1. uv run ruff check src/finreportparser/ tests/ 2>&1 | grep -i paddleocr || echo CLEAN
    Expected Result: no paddleocr-related F401 errors
    Evidence: .sisyphus/evidence/continued-opt-task-T30-imports.txt
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-task-T30-imports.txt`

  **Commit**: YES
  - Message: `chore: remove unused paddleocr imports`
  - Files: `src/finreportparser/fusion/quality.py`, `src/finreportparser/vlm/paddle_vl.py`, `tests/test_ocr_paddle.py`
  - Pre-commit: `uv run ruff check src/finreportparser/ tests/`

- [ ] T31. **Add ruff config to pyproject.toml**

  **What to do**:
  - Add a `[tool.ruff]` section to `pyproject.toml` enabling only `F401` (unused imports) and `E501` (line length) initially.
  - Set line length to 100 or 120 to match existing code style.
  - Exclude auto-generated or third-party directories if needed.
  - Run `uv run ruff check src/finreportparser/` to verify config is valid and produces no new errors beyond those already fixed.

  **Must NOT do**:
  - Do not enable full ruff rule set in this wave.
  - Do not add `.ruff.toml` if the project prefers `pyproject.toml`.

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: Config-only task.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 4 (with T30, T32, T33)
  - **Blocks**: T33, F5-F8
  - **Blocked By**: None

  **References**:
  - `pyproject.toml` — project config
  - Existing line-length style in source files
  - Ruff documentation for `pyproject.toml` configuration

  **Acceptance Criteria**:
  - [ ] `[tool.ruff]` section exists in `pyproject.toml` with `select = ["F401", "E501"]`
  - [ ] `uv run ruff check src/finreportparser/` runs and produces no errors
  - [ ] `uv run pytest tests/ -x -q` → 300 passed, 2 skipped

  **QA Scenarios**:
  ```
  Scenario: Ruff config active and clean
    Tool: Bash
    Steps:
      1. uv run ruff check src/finreportparser/
    Expected Result: 0 errors
    Evidence: .sisyphus/evidence/continued-opt-task-T31-ruff-config.txt
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-task-T31-ruff-config.txt`

  **Commit**: YES
  - Message: `chore: add ruff config with F401 and E501 rules`
  - Files: `pyproject.toml`
  - Pre-commit: `uv run ruff check src/finreportparser/`

- [ ] T32. **Replace print() with logging in batch/runner.py**

  **What to do**:
  - Replace all 11 `print()` statements in `src/finreportparser/batch/runner.py` with appropriate `logging.getLogger(__name__)` calls (info/debug/warning as appropriate).
  - Ensure progress messages remain visible at default log level (use `logger.info()` for progress, `logger.debug()` for verbose details).
  - Add a simple test verifying logs are emitted during batch run.

  **Must NOT do**:
  - Do not touch `print()` statements in `scripts/` or `tests/`.
  - Do not change the batch runner's CLI output contract (progress should still be visible by default).

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: Refactor limited to one file.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 4 (with T30, T31, T33)
  - **Blocks**: T33, F5-F8
  - **Blocked By**: None

  **References**:
  - `src/finreportparser/batch/runner.py` — file with 11 print statements
  - `src/finreportparser/utils/logging.py` — existing logger utility
  - `tests/unit/test_batch_runner.py` (if exists) or create one

  **Acceptance Criteria**:
  - [ ] `grep -c "print(" src/finreportparser/batch/runner.py` returns 0
  - [ ] `uv run pytest tests/ -x -q` → 300 passed, 2 skipped
  - [ ] Batch runner still emits progress logs at default level

  **QA Scenarios**:
  ```
  Scenario: No print statements in runner
    Tool: Bash
    Steps:
      1. grep -c "print(" src/finreportparser/batch/runner.py
    Expected Result: 0
    Evidence: .sisyphus/evidence/continued-opt-task-T32-print.txt

  Scenario: Batch runner logs progress
    Tool: Bash
    Steps:
      1. uv run pytest tests/ -v -k "batch_runner" 2>&1 | head -50
    Expected Result: tests pass, logs captured
    Evidence: .sisyphus/evidence/continued-opt-task-T32-logging.txt
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-task-T32-print.txt`
  - [ ] `.sisyphus/evidence/continued-opt-task-T32-logging.txt`

  **Commit**: YES
  - Message: `refactor(batch): replace print() with logging in runner.py`
  - Files: `src/finreportparser/batch/runner.py`, `tests/unit/test_batch_runner.py` (new or updated)
  - Pre-commit: `uv run pytest tests/ -x -q`

- [ ] T33. **Final ruff cleanup and verification**

  **What to do**:
  - Run `uv run ruff check src/finreportparser/` after T30-T32 and fix any remaining violations.
  - Run `uv run ruff check tests/` and fix any remaining violations that are safe to fix.
  - Run the full test suite to ensure no regressions.
  - Confirm the 3 originally blocking unused-import issues are resolved and ruff is clean.

  **Must NOT do**:
  - Do not fix ruff issues by adding `# noqa` comments unless absolutely necessary.
  - Do not change code logic unrelated to lint issues.

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: Final verification pass.
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO (depends on T30-T32)
  - **Parallel Group**: Wave 4 - finalization
  - **Blocks**: F5-F8
  - **Blocked By**: T30, T31, T32

  **References**:
  - `pyproject.toml` — ruff config from T31
  - `src/finreportparser/` and `tests/` — all source files
  - T30-T32 evidence

  **Acceptance Criteria**:
  - [ ] `uv run ruff check src/finreportparser/` → 0 errors
  - [ ] `uv run ruff check tests/` → 0 errors or documented exceptions
  - [ ] `uv run pytest tests/ -x -q` → 300 passed, 2 skipped
  - [ ] `uv run python -c "import finreportparser"` succeeds

  **QA Scenarios**:
  ```
  Scenario: Ruff clean on source and tests
    Tool: Bash
    Steps:
      1. uv run ruff check src/finreportparser/ tests/
    Expected Result: 0 errors
    Evidence: .sisyphus/evidence/continued-opt-task-T33-ruff-clean.txt
  ```

  **Evidence to Capture**:
  - [ ] `.sisyphus/evidence/continued-opt-task-T33-ruff-clean.txt`

  **Commit**: YES (or group with T30-T32)
  - Message: `chore: final ruff cleanup`
  - Files: any remaining files fixed
  - Pre-commit: `uv run ruff check src/finreportparser/ tests/ && uv run pytest tests/ -x -q`

---

## Final Verification Wave (MANDATORY — after ALL implementation tasks)

- [ ] F5. **Plan Compliance Audit** — `oracle`
  Read the plan end-to-end. For each "Must Have": verify implementation exists. For each "Must NOT Have": search codebase for forbidden patterns. Check evidence files exist in `.sisyphus/evidence/continued-opt-*/`. Compare deliverables against plan.
  Output: `Must Have [N/N] | Must NOT Have [N/N] | Tasks [N/N] | VERDICT: APPROVE/REJECT`

- [ ] F6. **Code Quality Review** — `unspecified-high`
  Run `uv run ruff check src/finreportparser/` + `uv run pytest tests/ -x -q` + `uv run mypy src/finreportparser/` (if mypy configured). Review changed files for `as any`, empty catches, `print()` in production, commented-out code, unused imports. Check AI slop patterns.
  Output: `Ruff [PASS/FAIL] | Tests [PASS/FAIL] | MyPy [PASS/FAIL] | Files [N clean/N issues] | VERDICT`

- [ ] F7. **Real Manual QA Regression** — `unspecified-high`
  Start from clean state. Run `uv run pytest tests/ -v`, `uv run python scripts/benchmark_kb_real.py --mode fast`, `uv run python scripts/benchmark_kb_real.py --mode balanced`. Execute every QA scenario from every task. Capture evidence to `.sisyphus/evidence/continued-opt-final-qa/`.
  Output: `Scenarios [N/N pass] | Integration [N/N] | Edge Cases [N tested] | VERDICT`

- [ ] F8. **Scope Fidelity Check** — `deep`
  For each task: read "What to do", read actual diff (`git log/diff`). Verify 1:1 — everything in spec was built, nothing beyond spec was built. Check "Must NOT do" compliance. Detect cross-task contamination.
  Output: `Tasks [N/N compliant] | Contamination [CLEAN/N issues] | Unaccounted [CLEAN/N files] | VERDICT`

---

## Commit Strategy

- **Atomic commits per task**: `type(scope): description` - include files changed
- Example: `fix(metrics): support year-prefixed metric values` - `src/finreportparser/fusion/metrics.py`, `tests/unit/test_fusion.py`, `tests/fixtures/golden_numbers.json`
- Pre-commit: `uv run pytest tests/ -x -q` must pass

---

## Success Criteria

### Verification Commands
```bash
uv run pytest tests/ -x -q                  # Expected: 300 passed, 2 skipped
uv run python scripts/benchmark_kb_real.py --mode fast  # Expected: metric_count >= 25, mean_sec_per_page <= 0.055
uv run python scripts/benchmark_kb_real.py --mode balanced  # Expected: success_rate >= 80%, no crashes
uv run ruff check src/finreportparser/      # Expected: 0 errors
uv run python -c "import finreportparser"   # Expected: import OK
```

### Final Checklist
- [ ] All "Must Have" present
- [ ] All "Must NOT Have" absent
- [ ] All tests pass
- [ ] Ruff clean
- [ ] No `print()` in `src/finreportparser/batch/runner.py`
- [ ] Balanced/max-quality benchmark completes on real KB PDFs
- [ ] User explicitly says "okay" after F5-F8

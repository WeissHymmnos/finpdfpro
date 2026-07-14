# learnings

- **Git Master Commit Discipline**: When committing multiple files, strictly adhere to the multiple commits rule (e.g., 5+ files require 3+ commits). Splitting commits by logical concern (e.g., plan file vs. benchmark evidence vs. other evidence) keeps the git history clean and atomic.
- **Boulder Configuration**: Verified that `.sisyphus/boulder.json` was already correctly configured to point to the `v0.2.0-all-fronts` plan.
- **pyproject.toml Consolidation**: Consolidated all pyproject.toml changes for Wave 0, including version bump to `0.2.0.dev0`, adding `smolvlm` optional dependencies, adding `slow` pytest marker, adding `I`, `B`, `UP` to ruff select, and configuring `mypy` with python_version="3.11", strict=false, ignore_missing_imports=true, and warn_unused_ignores=true.
- **Naming Bug Fix**: Fixed the naming bug in `scripts/benchmark_kb_real.py` where `max_quality` was used instead of `max-quality` in argparse choices.

- **cninfo API Endpoint**: The correct cninfo announcement query endpoint is `http://www.cninfo.com.cn/new/hisAnnouncement/query` (NOT `/new/announcement/query` which returns 404). Use POST with `application/x-www-form-urlencoded` content type.
- **cninfo Stock Parameter Fallback**: The `stock` parameter with `orgId` (e.g., `000001,gssz0000001`) works for some companies but returns 0 results for others (e.g., 比亚迪 002594, 中国平安 601318). Falling back to `searchkey` with the company name resolves this. HTML `<em>` tags in titles need stripping.
- **SOCKS Proxy Bypass**: The environment has `all_proxy=socks5://127.0.0.1:7897` which breaks httpx (requires `socksio` package). Using `trust_env=False` in `httpx.Client()` bypasses environment proxy settings entirely, which is fine for accessing Chinese domestic APIs.
- **Gitignore Directory Exclusion Pattern**: `data/` in .gitignore excludes the entire directory, making `!data/annual/pdf-list.txt` ineffective (git won't look inside excluded directories). Correct pattern: `/data/*` + `!/data/annual/` + `/data/annual/*` + `!/data/annual/pdf-list.txt` to re-include specific files.
- **Annual Report Download**: All 5 target companies' 2023 annual reports successfully downloaded (平安银行 294p, 贵州茅台 143p, 比亚迪 266p, 中国平安 334p, 万科A 324p). Total 1361 pages, 35.4 MB. All validated with pymupdf (page_count > 0).

- **Baseline Recording**: Recorded fresh baseline with 349 collected tests, 347 passed, 2 skipped, and KB fast benchmark success rate of 100.0% with 25 metrics.

- **PaddlePaddle 3.2.0 CPU Installation**: Successfully installed paddlepaddle 3.2.0 CPU from the official CPU index.
- **PaddleClas Dependency Resolution**: paddleocr's structure extraction requires `paddleclas` when `image_orientation=True`. However, `paddleclas` has strict dependencies on older numpy and opencv-python versions that conflict with the project's constraints. Installing `paddleclas` with `--no-deps` and manually installing its required dependencies (`prettytable`, `scikit-learn`, `six`, `faiss-cpu`) resolves the conflict while keeping numpy and opencv-python at their pinned versions.
- **PIR Mode Compatibility**: PaddlePaddle 3.2.0 defaults to PIR mode, which expects `inference.json` files for models. Since legacy model downloads only contain `.pdmodel` and `.pdiparams`, running structure extraction tests will fail with a `RuntimeError`. Setting the environment variable `FLAGS_enable_pir_api=0` disables PIR mode and allows the legacy models to load successfully.

## Wave 1 salvage (2026-07-14)
- ruff clean after wrapping E501 in paddle_vl._build_structured_description and smolvlm prompt string
- pytest: 362 passed, 1 skipped with FLAGS_enable_pir_api=0
- mypy advisory baseline: 33 errors / 12 files (not a gate); evidence v020-f4-t15-mypy-baseline.txt
- T1.6 markers already present: paddle on real OCR/structure tests; slow on real llama-server test
- ground_truth.json was gitignored by /data/annual/*; fixed with !/data/annual/ground_truth.json
- deleted stray root test_heuristic.py (not under tests/)
- annual fast --max-pages 10: success_rate PASS threshold; metric value scale mismatches remain (unit/million)
- do not commit data/annual/*.pdf


## Wave 2 (2026-07-14)
- T2.1 KB balanced + Paddle: table_blocks total 27 (max 9 on one PDF), success_rate 1.0, mean_sec_per_page 1.42. FLAGS_enable_pir_api=0 required.
- T2.2 annual balanced --max-pages 10: success_rate 1.0, total_metrics 31, table_blocks 15, metrics>0 on 4/5 PDFs (002594 had 0 metrics on first 10 pages).
- T2.3 max-quality: no ValidationError (naming fixed). Failures are missing optional MinerU magic-pdf — not mode bug. chart_blocks not demonstrated due to hard MinerU dependency in max-quality path.
- T2.4 multi-backend tests: LlamaCppHttpProvider must use httpx.Client(trust_env=False) because env SOCKS proxy breaks without socksio.
- T2.5 golden_numbers expanded 29→44 (+15 annual patterns); rules_numbers/fusion green.
- T2.6 doctor: paddlepaddle OK, transformers WARN, llama-server WARN; exit 0.
- pytest Wave 2 end: 400 passed, 1 skipped with FLAGS_enable_pir_api=0.


## Wave 3 (2026-07-14)
- T3.1 annual name metric_recall=0.3077 (8/26), value_recall=0.0385 — unit scale mismatches dominate (元/百万元/亿元); BYD 0 found under max_pages=10 (GT p.11).
- T3.2 broker tEDS: fast mean 0.50 (0 tables, text-header fallback) vs balanced mean 0.40 (5 table_blocks). Paddle produces tables; tEDS proxy can drop when GFM headers diverge from GT. KB still table_blocks=27.
- T3.3 paddle_vl structured desc non-empty on synthetic PNG; smolvlm graceful without transformers; llamacpp mocked (HTTP-only provider).
- T3.4 test_benchmark.py placeholder removed; 8 passed.
- T3.5 annual fast --max-pages 10: mean_sec_per_page=0.1366 (all <0.21 s/pg).
- compute_teds_proxy and ground_truth unchanged.

## Wave 4 (2026-07-14)
- README: removed MVP/stubbed; documented paddle_vl structured, smolvlm extra, llama-server, annual scripts, FLAGS_enable_pir_api=0, honest metrics (table_blocks 27, name recall ~0.31).
- CHANGELOG Keep a Changelog [0.2.0] - 2026-07-14.
- Version bump: pyproject + __init__ to 0.2.0; bare `uv sync` drops optional extras (dev/paddle) — reinstall with `--extra dev --extra paddle` + paddlepaddle CPU + paddleclas --no-deps for full 400-test suite.
- Final: 400 passed, 1 skipped; ruff clean; mypy advisory 33/12; KB fast 100%; annual fast --max-pages 5 PASS.
- Annotated tag v0.2.0 local only (not pushed).
- Do not modify plan checkboxes; orchestrator owns plan file.

## F2 quality (2026-07-14)
- pytest 400p/1s, ruff clean, mypy 33/12 identical to T1.5 baseline
- no print/TODO/slop; 2 intentional except ImportError: pass for optional GPU cleanup
- VERDICT APPROVE; evidence: .sisyphus/evidence/v020-final-F2-quality.txt

## F4 scope fidelity (2026-07-14T18:52:14+08:00)
- VERDICT APPROVE: Must-NOT all clean (no PyPI publish, torch/transformers only smolvlm extra, +11 METRIC_NAMES ≤15, ruff I/B/UP only new, configs untouched, QualityMode max-quality hyphen, annual PDFs gitignored).
- types.py only UP modernization; no QualityMode/value changes.
- Evidence: .sisyphus/evidence/v020-final-F4-scope.txt

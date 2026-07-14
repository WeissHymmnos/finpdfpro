# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-07-14

Internal milestone (git tag `v0.2.0`). Not published to PyPI.

### Added

- Annual-report corpus tooling: `scripts/download_annual_reports.py` (cninfo public API) and `scripts/benchmark_annual.py` with `data/annual/ground_truth.json` (PDFs gitignored).
- Extended financial `METRIC_NAMES` for annual-report balance sheet / income / cash-flow patterns (capped expansion).
- Expanded golden number fixtures for annual-report regression cases.
- `paddle_vl` structured chart description (layout-aware OCR text, not keyword-only stubs).
- `smolvlm` provider with lazy Hugging Face Hub client (`SmolVLM-256M-Instruct`); optional extra `smolvlm`.
- Multi-backend VLM registry wiring: `none` | `paddle_vl` | `smolvlm` | `llamacpp_http` (llama-server sidecar).
- Doctor checks for paddlepaddle, transformers, and `llama-server` on PATH.
- Ruff rule categories `I`, `B`, `UP`; advisory mypy config (`strict = false`).
- Pytest markers: `paddle`, `broker`, `slow`.
- Optional `paddle` extra and documented PaddlePaddle 3.2.0 CPU install path.

### Changed

- Version **0.1.0 → 0.2.0**.
- README synced to v0.2.0 reality (quality modes, VLM backends, annual benchmarks, optional deps).
- `test_benchmark.py` placeholder replaced with real assertions.
- KB benchmark harness accepts CLI mode `max-quality` (hyphen) consistent with `Config.mode`.

### Fixed

- max-quality argparse / pydantic `ValidationError` from `max_quality` vs `max-quality` mismatch.
- Ruff I/B/UP violations across `src/finreportparser/`.
- `llamacpp_http` client uses `httpx.Client(trust_env=False)` so env SOCKS proxies without `socksio` do not break local sidecar calls.
- Paddle 3.2.0 structure path documented with `FLAGS_enable_pir_api=0` for legacy model files.

### Notes

- KB balanced + Paddle: **table_blocks total 27** on the strategy-report suite.
- Annual name metric_recall ≈ **0.31**; value recall limited by unit scale mismatches.
- Full max-quality table path still depends on optional MinerU (`magic-pdf`).
- Tests: **400 passed, 1 skipped** (Wave 3/4 baseline with `FLAGS_enable_pir_api=0`).

## [0.1.0] - 2026-07-11

Initial MVP: PyMuPDF text pipeline, optional PaddleOCR, quality modes, CLI parse/batch/doctor.

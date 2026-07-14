# FinReportParser v0.2.0 Release Summary

**Date**: 2026-07-14  
**Tag**: `v0.2.0` (annotated, local only — not pushed)  
**Form**: Internal milestone (not PyPI)

## Version

- `pyproject.toml` / package: **0.2.0** (was `0.2.0.dev0` / `__init__` was `0.1.0`)

## Wave 4 commits

```
fba6f6d docs(evidence): finalize v0.2.0 tag evidence file
7c39f89 docs(evidence): Wave 4 notepad learnings (T4.1–T4.4 release)
2188aff chore(release): git tag v0.2.0 (annotated) + release summary
abbb8ec chore(release): bump version to 0.2.0 + final verification (400 tests, ruff clean)
3632191 docs: add CHANGELOG.md (Keep a Changelog format) for v0.2.0
58b6d1b docs: sync README with v0.2.0 reality (VLM backends, annual corpus, quality modes)
```

## Verification (T4.3)

| Check | Result |
|-------|--------|
| `pytest tests/ -q` (`FLAGS_enable_pir_api=0`) | **400 passed, 1 skipped** |
| `ruff check src/finreportparser/` | **All checks passed** |
| `mypy ... --ignore-missing-imports` | **Advisory**: 33 errors / 12 files (T1.5 baseline) |
| KB `--mode fast` | success_rate **100%**, total_metrics **24**, PASS |
| Annual `--mode fast --max-pages 5` | **PASS**, metrics FOUND on multiple PDFs |

## Honest product numbers (Wave 2–3)

- KB balanced + Paddle: **table_blocks total 27**
- Annual name metric_recall ≈ **0.31** (value recall limited by unit scale)
- max-quality: naming bug fixed; full MinerU path optional / may be missing
- Paddle structure: needs `FLAGS_enable_pir_api=0` + paddleclas for image_orientation path

## Fronts delivered

1. Annual corpus + harness + METRIC_NAMES extension  
2. Paddle tables (optional install; balanced table_blocks > 0)  
3. VLM: paddle_vl structured, smolvlm lazy, llamacpp_http sidecar  
4. Release polish: README, CHANGELOG, ruff I/B/UP, doctor, tag  

## Guardrails respected

- No PyPI publish  
- No force push / no tag push  
- No committed annual PDFs  
- Version is not `.dev0`  

## Evidence index

See `.sisyphus/evidence/v020-*` (Wave 0–4). Key release files:

- `v020-f4-t41-readme-sync.txt`
- `v020-f4-t42-changelog.txt`
- `v020-f4-t43-final-verification.txt`
- `v020-f4-t44-git-tag.txt`
- `v020-release-summary.md` (this file)

# learnings — code quality cleanup (2026-07-12)

## Pass 1
- Fixed E501 in test_page_router.py and test_pdf_text.py by splitting long strings
- Auto-fixed 408 W293 trailing-whitespace-on-blank-line issues across src/ and tests/
- Commit: bc4d53c style: ruff E501 fixes and trailing whitespace cleanup

## Pass 2
- Expanded ruff select: F401, E501, W291, W293, F841, E711, E712
- Fixed P0 silent `except Exception: pass` in cli.py doctor()
- Removed dead no-op branches (BLANK pass, paddle_vl empty elif)
- Logged OSError/health-check failures at debug instead of silent pass
- Removed unused time.time() in sidecar
- Commit evidence: code-quality-cleanup-pass2.txt
- Tests: 336 passed, 2 skipped; ruff clean

## Intentionally deferred
- isort (I) and pyupgrade (UP): ~250 mechanical fixes — safe but large churn; enable later if desired
- Full docstring (D) rules: content work, not autofix-only
- mypy: not configured; separate typing wave
- Remaining `except Exception:` with handlers in pdf_images/toc/cache: compatibility shims, not silent pass

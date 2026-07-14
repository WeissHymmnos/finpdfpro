# learnings

- **Git Master Commit Discipline**: When committing multiple files, strictly adhere to the multiple commits rule (e.g., 5+ files require 3+ commits). Splitting commits by logical concern (e.g., plan file vs. benchmark evidence vs. other evidence) keeps the git history clean and atomic.
- **Boulder Configuration**: Verified that `.sisyphus/boulder.json` was already correctly configured to point to the `v0.2.0-all-fronts` plan.
- **pyproject.toml Consolidation**: Consolidated all pyproject.toml changes for Wave 0, including version bump to `0.2.0.dev0`, adding `smolvlm` optional dependencies, adding `slow` pytest marker, adding `I`, `B`, `UP` to ruff select, and configuring `mypy` with python_version="3.11", strict=false, ignore_missing_imports=true, and warn_unused_ignores=true.
- **Naming Bug Fix**: Fixed the naming bug in `scripts/benchmark_kb_real.py` where `max_quality` was used instead of `max-quality` in argparse choices.

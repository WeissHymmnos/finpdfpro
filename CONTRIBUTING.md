# Contributing to FinReportParser

Thanks for helping improve FinReportParser. This repository is a **dual-stack** project:

| Stack | Role |
| :--- | :--- |
| **Python** (`src/finreportparser/`) | Full product: lite / balanced / quality profiles, OCR, structure, VLM, batch |
| **Rust** (`crates/finreportparser/`) | Core **lite** path: digital PDF text layer → tables → markdown/JSON |

## Prerequisites

- Python **3.11–3.13**, [uv](https://github.com/astral-sh/uv)
- Rust **stable** (1.75+ recommended), via [rustup](https://rustup.rs)

Optional ML extras (Paddle / torch) are **not** required for core CI.

## Setup

```bash
# Python
uv sync --extra dev

# Rust (from repo root — Cargo workspace)
cargo test -p finreportparser
```

## Development workflow

1. Create a branch from `master` / `main`.
2. Make focused changes with tests.
3. Run the same checks CI runs (below).
4. Open a PR with a clear description and linked issue if any.

### Python checks

```bash
uv run ruff format --check src tests scripts
uv run ruff check src tests scripts
uv run mypy src/finreportparser
uv run pytest tests/unit tests/fusion tests/vlm -q

# Text-layer token recall gate (fixtures must stay at 1.000)
uv run python scripts/audit_text_recall.py tests/fixtures tests/fixtures/broker --min-recall 1.0
```

CLI smoke:

```bash
uv run finreportparser --help
uv run finreportparser doctor
```

### Rust checks

```bash
cargo test -p finreportparser
cargo build -p finreportparser --release
cargo run -p finreportparser -- doctor
cargo run -p finreportparser -- parse tests/fixtures/sample_digital.pdf --out /tmp/frp-out
```

## Code style

- **Python**: Ruff format + lint (see `pyproject.toml`); prefer typed public APIs; lazy-import heavy optional backends.
- **Rust**: `cargo fmt` / `cargo clippy` welcome; keep the lite path free of GPU/OCR deps.
- Prefer fixture-backed tests under `tests/fixtures/` for cross-language regression.

## Pull requests

- Keep PRs reviewable (one concern per PR when possible).
- Do not commit large binary dumps, model weights, or local parse outputs (`*_lite.md` at repo root is gitignored).
- Update `CHANGELOG.md` under **Unreleased** or the next version section for user-visible changes.
- License of contributions is **Apache-2.0** (same as the project).

## Architecture notes

See `docs/architecture.md` for process topology and memory constraints. Rust layout is summarized under **Dual-language layout** in that document.

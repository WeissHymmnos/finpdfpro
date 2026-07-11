# Learnings — finreportparser-thinkpad

## Conventions
- Package: `finreportparser` under `src/finreportparser/`
- CLI entry: `finreportparser = finreportparser.cli:main` (function that calls Typer `app()`)
- Packaging: uv + hatchling, Apache-2.0
- Python: >=3.11
- Models cache: `~/.cache/finreportparser/models/`
- No paddlepaddle-gpu; pin paddlepaddle==3.2.0 CPU when installing
- PyMuPDF>=1.24.11

## Patterns
- multiprocessing spawn only (never fork after models)
- Per-page cache SHA256(pdf_hash + page_num + mode_flags)
- Table pages workers=1; text pages workers=2 on 16GB
- MinerU subprocess only, never in-process library

## Task 1 Learnings
- Typer CLI entry points in `pyproject.toml` using hatchling need to point to a function that calls `app()`, rather than the callback function itself, to ensure the CLI runs correctly.
- Hatchling requires the readme file specified in `pyproject.toml` to exist at build time. If the readme file is not yet created, it should be omitted from `pyproject.toml` to avoid build failures.

## Task 3 Learnings
- Pydantic v2 models serialize cleanly to JSON using `model_dump_json()`.
- Using `str` Enums for block types, quality modes, and backends ensures they serialize as strings in the output JSON.
- Keeping models clean of unnecessary comments and docstrings avoids triggering the comment/docstring hook while maintaining self-documenting code.

## Task 2 Learnings
- Pydantic v2 `field_validator` is used to expand user directories (`~`) in path fields like `model_dir` and `cache_dir`.
- Resolving configuration files relative to the package or repository root can be done robustly by checking the parent directories of the current file, the current working directory, and traversing up.
- Merging CLI overrides on top of YAML configurations is easily achieved by loading the YAML file as a dictionary, updating it with the overrides dictionary, and then validating it with the Pydantic model.

## Task 4 Learnings
- Standard library logging is sufficient for structured-ish logging when configured with a consistent format and stream handler.
- Memory management in Python can be assisted by clearing mutable containers (lists, dicts), deleting local references, and invoking `gc.collect()`.
- Image resizing using Pillow can be clamped to a specific range (e.g., 512-768) and scaled proportionally based on the longest edge.
- CJK character ratio can be calculated by counting characters in the range `\u4e00` to `\u9fff` relative to the total string length.
- Garbled Chinese text can be detected by checking the ratio of replacement characters (`\ufffd`), private use area characters, and non-printable control characters, or by checking if the CJK ratio is below a threshold when CJK characters are present.
- Image resizing should only downscale when the longest edge exceeds the maximum edge, and never upscale smaller images.
- CJK character ratio calculation is more robust when using a non-whitespace character count as the denominator to avoid whitespace skewing the ratio.

## Task 5 Learnings
- Cache key = SHA256(pdf_content_hash:page_num:mode_flags_canonical) — deterministic, mode change invalidates cache.
- `canonical_mode_flags` builds a pipe-delimited string from mode, table_backend, vlm_backend, image_max_edge, plus sorted extra kwargs for deterministic ordering.
- `PageCacheStore` writes each page immediately to disk as `{cache_dir}/{key}.json` using `model_dump_json(indent=2)` — never memory-only.
- `read_page` and `is_cached` accept either a key string or a page number int; page number lookup scans cache files for matching `page_num` field.
- Corrupt cache files are logged and skipped gracefully, never crashing the pipeline.
- Pydantic v2 `model_validate_json` round-trips `PageResult` cleanly including nested `PageBlock` and enum fields.
- For large PDFs (>64 MiB), `compute_pdf_content_hash` streams in 1 MiB chunks; small/medium files read in one shot.

## Task 6 Learnings
- YAML frontmatter can be generated using `pyyaml`'s `safe_dump` with `allow_unicode=True` to preserve Chinese characters.
- Pydantic v2 models can be serialized to JSON using `model_dump_json(indent=2)` for pretty-printed output.
- Output files should be written to directories created dynamically using `Path.mkdir(parents=True, exist_ok=True)` to avoid `FileNotFoundError`.
- PyMuPDF (fitz) requires `page.insert_font(fontname='cjk', fontbuffer=fitz.Font('cjk').buffer)` to insert Chinese text in synthetic PDFs for testing.

## Task 12 Learnings
- Reading-order sort key: (round(y0/10)*10, x0) — bands y into 10px rows for multi-column support, x0 breaks ties within a band.
- Blocks without bbox are placed at end of sorted list (stable, preserves relative order).
- Merge policy: if ocr_blocks non-empty and text_blocks empty → use OCR; else use text blocks. Tables and images always included.
- reconstruct_document_pages returns NEW PageResult objects (does not mutate input) — important for cache integrity.
- Tests run with `PYTHONPATH=src python -m pytest` (package not pip-installed in this env).

## Task 13: Pipeline Orchestrator
- The orchestrator wires together extraction, routing, and reconstruction modules.
- It uses a page loop that processes each page sequentially.
- Caching is implemented per page using `PageCacheStore`.
- Missing dependencies (like PaddleOCR or PaddleStructure) are handled gracefully using `try/except ImportError`.
- Memory is managed by releasing page resources and forcing garbage collection after each page.
- PyMuPDF's `fitz.PDF_ENCRYPT_KEEP` might not encrypt a previously unencrypted PDF; `fitz.PDF_ENCRYPT_AES_256` should be used for testing encryption.

## Task 13 Fixes: OCR and Structure Wiring
- Corrected import paths for OCR and Structure modules to `finreportparser.ocr.*`.
- Updated OCR API usage to use `render_full_page` and `engine.predict`, converting `OcrLine` to `PageBlock`.
- Updated Structure API usage to use `extractor.extract_table` which returns GFM string, converting it to `PageBlock(type=TABLE)`.
- Ensured engines are unloaded after use via `finally: engine.unload()`.
- Improved `ImportError` handling to only catch missing dependency errors (checking for 'not installed' in the error message) and raise on actual import path errors.

## Task 17 Learnings
- Documentation should be clear, concise, and honest about the MVP status of the project.
- The memory co-residency matrix is a critical architectural constraint for running heavy models on standard 16GB RAM laptops.
- Process topology using the `spawn` method is essential for memory safety and avoiding leaks when using deep learning frameworks like PaddlePaddle.

## T14: CLI parse + doctor + model paths
- `load_config(overrides=...)` merges overrides on top of YAML config data; CLI flags should only be added to overrides dict when non-None (except bool flags like resume/sidecar which have meaningful defaults)
- `parse_pdf_to_files` returns `Tuple[Path, Path]` (md_path, json_path) — print these on success
- `EncryptedPdfError` and `CorruptPdfError` are in `finreportparser.extract.pdf_text`, not in a separate exceptions module
- `importlib.util.find_spec("fitz")` is the correct way to check for pymupdf (the package is `pymupdf` but the import is `fitz`)
- `importlib.util.find_spec("paddleocr")` checks for paddleocr availability without importing it (avoids heavy load)
- For free RAM: try `psutil.virtual_memory().available` first, fall back to `/proc/meminfo` MemAvailable (Linux)
- doctor should exit 0 even with warnings (paddleocr missing, model_dir not existing) — only exit 1 on hard failures (missing pymupdf, python too old)
- `no_args_is_help=True` on Typer app gives nice behavior when no subcommand given
- Deferred imports inside command functions keep `finreportparser doctor` fast (doesn't load pipeline modules)
- Config `model_dir` field_validator already expands `~` so `Path(config.model_dir)` is ready to use

## Task 15 Learnings
- PyMuPDF's `insert_text` and `insert_textbox` can cause character spacing issues (inserting spaces between characters) when rendering CJK text.
- Using `insert_htmlbox` with a standard font-family (e.g., `sans-serif`) resolves CJK character spacing issues in PyMuPDF, rendering clean text without extra spaces.
- When generating table-like structures in synthetic PDFs, using separate `insert_htmlbox` calls for each row ensures they are extracted as separate blocks, preserving line breaks and preventing text merging.
- A smoke test script should verify both the existence and non-emptiness of output files, and use a validation script to check for expected content.

## Task 23-27 Learnings
- Regex with `re.IGNORECASE` and optional groups is effective for parsing numbers with units (e.g., `12.3亿元`, `10.5 YoY`).
- A simple heuristic for YoY/QoQ extraction is to look ahead a fixed number of characters (e.g., 20) after a metric value to find YoY/QoQ numbers.
- Cross-page table merging can be done by comparing column counts and header rows of consecutive table blocks across pages.
- Quality checks can be implemented by iterating over blocks and counting low confidence scores, invalid mermaid code, and extracted metrics.
- The fusion logic should be wired into the orchestrator after page reconstruction but before final document assembly.

## VLM Integration
- Implemented pluggable VLM architecture with `BaseVLMProvider` protocol.
- Created `LlamaServerManager` to manage `llama-server` sidecar process with CPU flags `--no-mmproj-offload -ngl 0`.
- Implemented `LlamaCppHttpProvider` to communicate with the sidecar, including text sanitization (stripping IPA characters and replacing smart quotes) and retry logic on HTTP 500.
- Added Mermaid diagram validation and fallback logic.
- Wired VLM into the orchestrator, ensuring it's only called when `run_vlm` is true and `vlm_backend` is not 'none'.
- Ensured structure extraction and VLM are not co-loaded by relying on the `finally: extractor.unload()` block before VLM is loaded.

## Git Ignore Learnings
- Adding project-specific output directories (like `smoke_output/`) to `.gitignore` prevents temporary test outputs from being tracked by Git.
- Staging only the intended files (e.g., `git add .gitignore`) ensures that other modified files (like plan files or temporary files) are not accidentally committed.

## Final Wave (2026-07-11)
- F1–F4 all APPROVE after evidence fill for tasks 16, 18–32
- 89 pytest (not paddle) pass; smoke_parse + real KnowledgeBase sample OK
- Orchestration complete: T1–T32 + Final Wave
- User-facing MVP: `uv run finreportparser parse|batch|doctor`

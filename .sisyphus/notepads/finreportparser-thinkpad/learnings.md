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


# Quality Modes

FinReportParser supports three processing modes to balance speed and quality. Select the mode with the `--mode` CLI flag. The max-quality value is always **`max-quality`** (hyphen).

## Fast Mode (`--mode fast`)

Fast mode is designed for speed and minimal resource usage. Best for digital PDFs with clean extractable text.

*   **Text Extraction**: PyMuPDF text extraction only.
*   **OCR**: Disabled.
*   **Table Extraction**: Basic text-based table reconstruction.
*   **VLM Processing**: Disabled.
*   **Memory Footprint**: Very low (under 1GB RAM).
*   **Concurrency**: Up to 2 worker processes.

## Balanced Mode (`--mode balanced`)

Default mode. Good balance of speed and quality for most financial reports.

*   **Text Extraction**: PyMuPDF with automatic garbled-text detection.
*   **OCR**: RapidOCR (small PP-OCR ONNX model, ~15 MB) on scanned/garbled pages, thin chart/mixed pages, or pages flagged by the router. Install with `uv sync --extra rapidocr`.
*   **Table Extraction**: PP-StructureV3 → GFM markdown when Paddle is available; otherwise text heuristics.
*   **VLM Processing**: Off by default (`--vlm-backend none`).
*   **Memory Footprint**: Low for the OCR path (~0.3–0.5 GB); table structure can temporarily raise it.
*   **Measured cost**: 600519 年报第 1 页光栅化后，lite 无文本 / 0.14 s，balanced RapidOCR 1.24 s 取得 6 行封面文字；同页数字版 balanced 不跑 OCR，约 0.08 s。扫描版含表格页约 3.3 s，输出 1.8k 字符 OCR 文本。
*   **Concurrency**: 2 workers for text-only pages; 1 worker for table structure.

Set `FLAGS_enable_pir_api=0` when using PaddlePaddle 3.2.0 with legacy structure model files.

## Max-Quality Mode (`--mode max-quality`)

Prioritizes extraction accuracy over speed. Uses advanced table backends and optional VLM for charts.

*   **Text Extraction**: Same hybrid path as balanced.
*   **OCR**: PaddleOCR when needed (if installed).
*   **Table Extraction**: Paddle PP-StructureV3 and/or optional MinerU (`magic-pdf` / `--extra mineru`) via subprocess.
*   **VLM Processing**: Enabled when `--vlm-backend` is `paddle_vl`, `smolvlm`, or `llamacpp_http` (see README).
*   **Memory Footprint**: High (can exceed 12GB RAM).
*   **Concurrency**: 1 worker for table and VLM tasks.

MinerU is optional; without it, max-quality still runs but advanced MinerU table path is unavailable.

## Cloud profile (`--profile cloud`)

Sends the whole PDF to Mistral OCR (`POST https://api.mistral.ai/v1/ocr`, model `mistral-ocr-latest`). No local OCR / structure / VLM models are loaded.

*   **Auth**: `MISTRAL_API_KEY` (optional `MISTRAL_OCR_MODEL`, `MISTRAL_API_BASE`)
*   **CLI**: `finreportparser parse report.pdf --profile cloud`
*   **Page OCR only**: `--ocr-backend mistral` keeps the local router and calls Mistral per page image


## Header / footer stripping (optional)

By default the pipeline **drops** detected page headers and footers (geometry
bands, broker patterns, cross-page repeats) and also cleans residual HF lines
when writing markdown.

| Control | How |
| :--- | :--- |
| Config YAML | `strip_headers_footers: true` / `false` |
| Python API | `load_config(overrides={"strip_headers_footers": False})` |
| CLI | `--strip-headers-footers` / **`--no-strip-headers-footers`** |

```bash
# Keep headers/footers and section-like top lines as extracted
uv run finreportparser parse report.pdf --profile lite \
  --no-strip-headers-footers --out ./output/keep_hf
```

When off:

1. Orchestrator does **not** run `filter_document_headers_footers`
2. Markdown render keeps `HEADER`/`FOOTER` blocks and does not scrub HF lines

Default remains **on** for research PDFs where broker stamps and disclaimers
are usually noise.

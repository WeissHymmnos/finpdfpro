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
*   **OCR**: PaddleOCR on scanned or garbled pages (if Paddle is installed).
*   **Table Extraction**: PP-StructureV3 → GFM markdown when Paddle is available; otherwise text heuristics.
*   **VLM Processing**: Off by default (`--vlm-backend none`).
*   **Memory Footprint**: Moderate (peaks ~8–10GB during table structure).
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

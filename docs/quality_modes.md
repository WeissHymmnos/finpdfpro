# Quality Modes

FinReportParser supports three processing modes to balance speed and quality. You can select the mode using the `--mode` CLI flag.

## Fast Mode (`--mode fast`)

Fast mode is designed for speed and minimal resource usage. It is best suited for digital PDFs that contain clean, extractable text.

*   **Text Extraction**: PyMuPDF text extraction only.
*   **OCR**: Disabled.
*   **Table Extraction**: Basic text-based table reconstruction.
*   **VLM Processing**: Disabled.
*   **Memory Footprint**: Very low (under 1GB RAM).
*   **Concurrency**: Runs with up to 2 worker processes.

## Balanced Mode (`--mode balanced`)

Balanced mode is the default mode. It provides a good balance between speed and extraction quality for most financial reports.

*   **Text Extraction**: PyMuPDF text extraction with automatic garbled text detection.
*   **OCR**: Runs PaddleOCR on scanned pages or pages with garbled text.
*   **Table Extraction**: Uses PP-StructureV3 to extract tables as GFM markdown.
*   **VLM Processing**: Stubbed/disabled by default.
*   **Memory Footprint**: Moderate (peaks at 8 to 10GB RAM during table structure extraction).
*   **Concurrency**: Runs with 2 workers for text-only pages, but serializes to 1 worker for table structure extraction to prevent out-of-memory errors.

## Max-Quality Mode (`--mode max-quality`)

Max-quality mode prioritizes extraction accuracy over speed. It uses advanced models and external tools to handle complex layouts, charts, and tables.

*   **Text Extraction**: PyMuPDF text extraction with automatic garbled text detection.
*   **OCR**: Runs PaddleOCR on scanned pages or pages with garbled text.
*   **Table Extraction**: Uses PP-StructureV3 or optional advanced backends like MinerU (via subprocess).
*   **VLM Processing**: Enables VLM processing for charts and flowcharts (future integration).
*   **Memory Footprint**: High (can exceed 12GB RAM).
*   **Concurrency**: Runs with 1 worker process for table and VLM tasks to ensure stability.

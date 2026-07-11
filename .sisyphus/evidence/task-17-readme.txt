7:## Installation
13:uv sync
16:uv sync --extra vlm --extra mineru --extra openvino
27:## Doctor Command
32:uv run finreportparser doctor
37:## Usage Examples
42:uv run finreportparser parse path/to/report.pdf --mode balanced --out ./output
48:uv run finreportparser batch path/to/dir --mode fast --out ./output
59:## Quality Modes
63:*   `--fast`: PyMuPDF text extraction only. Skips OCR and VLM. Best for digital PDFs.
64:*   `--balanced`: Hybrid extraction. Uses PyMuPDF text extraction, falls back to PaddleOCR for scanned pages or garbled text, and runs table structure extraction.
67:## Memory Co-residency Matrix
78:## License

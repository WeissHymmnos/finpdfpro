# FinReportParser

FinReportParser is a CPU-first local Chinese financial research report PDF batch parser. It runs efficiently on standard laptops like a ThinkPad.

This project is currently in MVP status. The text extraction and OCR pipeline are fully functional. The VLM integration is stubbed, and PaddleOCR is optional.

## Installation

Use `uv` to manage dependencies and install the package.

```bash
# Install core package
uv sync

# Install with optional extras
uv sync --extra vlm --extra mineru --extra openvino
```

### PaddlePaddle CPU Installation Note

To run the OCR and table structure extraction on CPU, install the CPU version of PaddlePaddle from the official Paddle index:

```bash
uv pip install paddlepaddle==3.2.0 -i https://www.paddlepaddle.org.cn/packages/stable/cpu/
```

## Doctor Command

Verify your environment setup and check for missing dependencies:

```bash
uv run finreportparser doctor
```

This command checks Python version, imports, free RAM, model directories, and OpenVINO/ONNX availability.

## Model Management

Models are downloaded lazily by default when first used. You can pre-download them using the provided script:

```bash
./scripts/download_models.sh --dry-run
```

## Smoke Testing

You can run a smoke test on a real sample PDF to verify the pipeline:

```bash
./scripts/smoke_real_sample.py
```

## Usage Examples

### Parse a Single PDF

```bash
uv run finreportparser parse path/to/report.pdf --mode balanced --out ./output
```

### Batch Parse a Directory

```bash
uv run finreportparser batch path/to/dir --mode fast --out ./output
```

### Environment Variables

You can configure the default directory for sample PDFs using the following environment variable:

```bash
export FINREPORTPARSER_SAMPLE_DIR="path/to/samples"
```

## Quality Modes

We support three processing modes to balance speed and quality:

*   `--fast`: PyMuPDF text extraction only. Skips OCR and VLM. Best for digital PDFs.
*   `--balanced`: Hybrid extraction. Uses PyMuPDF text extraction, falls back to PaddleOCR for scanned pages or garbled text, and runs table structure extraction.
*   `--max-quality`: Full pipeline. Enables advanced table backends like MinerU and VLM processing for charts.

### Local VLM (paddle_vl)

Use `--vlm-backend paddle_vl` to run chart understanding locally via PaddleOCR — no cloud model or llama-server required. It runs OCR on chart image crops and infers chart type (bar/line/pie) from detected text keywords. Requires `paddleocr` installed (see PaddlePaddle CPU note above).

## Memory Co-residency Matrix

To run safely on a 16GB RAM machine, we enforce strict memory limits. We never load multiple heavy models at the same time.

| Page Class | Allowed in RAM | Workers |
| :--- | :--- | :--- |
| Text-only / light OCR | PyMuPDF + PP-OCRv6_small | 2 |
| Table structure | PyMuPDF + PP-StructureV3 | 1 |
| VLM chart/flow | PyMuPDF + llama-server sidecar | 2 (VLM shared) |
| MinerU table | MinerU subprocess | 1 |

## License

This project is licensed under the Apache-2.0 License.

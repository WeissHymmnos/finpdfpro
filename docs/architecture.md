# Architecture Notes

This document describes the system architecture and design decisions for FinReportParser.

## Dual-language layout

| Path | Language | Responsibility |
| :--- | :--- | :--- |
| `src/finreportparser/` | Python | Full pipeline: profiles, OCR, structure, VLM, batch, cache |
| `crates/finreportparser/` | Rust | **Lite core**: digital text layer → page blocks → GFM repair → md/json CLI |
| `tests/fixtures/` | Shared | Regression PDFs used by both stacks |

## Design borrowed from MinerU / Marker

We do **not** vendor MinerU or Marker code (license/size). We integrate their
**architectural ideas** into the native Apache-2.0 pipeline:

| Idea | Source | Our module |
| :--- | :--- | :--- |
| `auto \| txt \| ocr` method | MinerU CLI `-m` | `pipeline/method_select.py`, config `parse_method` |
| Multi-stage pipeline + backends | MinerU pipeline / VLM | `pipeline/stages.py`; `table_backend` paddle\|mineru |
| Multi-column reading order | Marker / MinerU layout sort | `pipeline/reading_order.py`, config `reading_order` |
| Flat `content_list` intermediate | MinerU `content_list.json` | `pipeline/content_list.py` → `DocumentResult.content_list` |
| Optional heavy table engine | MinerU subprocess | `ocr/mineru_backend.py` (CLI adapter only) |
| Coarse route then fine extract | MinerU2.5 / Marker stages | `page_router` then text tables → OCR → structure → VLM |

```text
method_select → text_layer → layout_route → tables_text
    → ocr? → tables_structure? → vlm_charts? → reading_order
    → postprocess (HF strip, repair) → emit (md/json/content_list)
```

CLI:

```bash
uv run finreportparser parse report.pdf --parse-method auto --reading-order columns
uv run finreportparser parse scan.pdf --parse-method ocr --table-backend mineru
```

The Rust binary is `finreportparser-rs`. It does **not** call into Python; both stacks share fixture expectations (page markers, non-empty text/tables), not byte-identical markdown.

## Process Topology

To avoid memory leaks and handle heavy model loads safely, we use a multiprocessing model with the `spawn` start method.

```
[CLI / Batch Runner]
       │
       ├── (spawn) ──> [Worker Process 1] (Page processing, OCR, Table extraction)
       │
       └── (spawn) ──> [Worker Process 2] (Page processing, OCR, Table extraction)
```

Each worker process handles pages independently. When a worker finishes processing a page, it releases resources and triggers garbage collection.

## Error taxonomy

Public/library boundaries prefer `finreportparser.exceptions`:

| Class | Use |
| :--- | :--- |
| `ConfigError` | Missing/invalid YAML or overrides |
| `DocumentError` | Encrypted/corrupt PDF (also `EncryptedPdfError` / `CorruptPdfError`) |
| `BackendUnavailable` | Optional OCR/VLM/structure not installed |
| `ExtractionFailed` | Backend loaded but page/region failed |

## Llama-Server Sidecar

Optional VLM path: run a single `llama-server` instance as a sidecar process (`vlm/sidecar.py`, `vlm/llamacpp_http.py`).

```
[CLI / Batch Runner] ── (HTTP) ──> [llama-server sidecar] (VLM model loaded)
```

All worker processes will communicate with this single sidecar via HTTP. This prevents loading the VLM model multiple times in memory.

## Page Cache

We implement a disk-based page cache to support resuming interrupted jobs.

*   **Cache Key**: `SHA256(pdf_content_hash + page_num + mode_flags_canonical)`
*   **Storage**: Page results are saved as JSON files under the `./output/{pdf_stem}/.cache/` directory.
*   **Resume Behavior**: If a page cache file exists and matches the current configuration, the orchestrator skips processing that page and loads the cached result.

## Memory Co-residency Matrix

To run on standard laptops with 16GB RAM, we enforce strict limits on which models can be loaded at the same time.

| Page Class | Allowed in RAM | Workers |
| :--- | :--- | :--- |
| Text-only / light OCR | PyMuPDF + PP-OCRv6_small | 2 |
| Table structure | PyMuPDF + PP-StructureV3 | 1 |
| VLM chart/flow | PyMuPDF + llama-server sidecar | 2 (VLM shared) |
| MinerU table | MinerU subprocess | 1 |

### Co-residency Constraints

We never load PP-StructureV3, the VLM model, and MinerU together.
Before starting table structure extraction, we unload OCR models if needed. The system unloads PP-StructureV3 before starting VLM tasks. MinerU runs as a subprocess. We unload other heavy models before invoking it.

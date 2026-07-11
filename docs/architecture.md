# Architecture Notes

This document describes the system architecture and design decisions for FinReportParser.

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

## Llama-Server Sidecar (Future)

For VLM processing, we plan to run a single `llama-server` instance as a sidecar process.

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

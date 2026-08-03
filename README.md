# FinReportParser

**CPU-first Chinese financial research report PDF parser** — vertical open-source dual-stack for broker/digital PDFs on a laptop.

**License:** [Apache-2.0](LICENSE) · **Python** full product + **Rust** lite core · **v0.5.0**

| Stack | Role |
| :--- | :--- |
| **Python** | `lite` / `balanced` / `quality` profiles, text-layer tables, OCR, PP-StructureV3, edge VLM |
| **Rust** | OCR-free lite path: digital text layer → tables → markdown/JSON |

**Vertical focus:** Chinese digital & broker research PDFs (tables, headers/footers, metrics).  
**Reproducible eval:** [docs/vertical_eval.md](docs/vertical_eval.md) · `scripts/eval_vertical.py`

### Python profiles

| Profile | Goal | Typical 36-page digital research PDF |
| :--- | :--- | :--- |
| `lite` | Fast + low RAM | ~1.7s, ~140MB RSS, text-layer tables, no OCR/VLM/Structure |
| `balanced` | Default production | text tables first; structure only if text weak; VLM off by default |
| `quality` | Max fidelity | text tables + structure + edge VLM charts |

Also: classify-first charts, table repair, optional header/footer strip
(`--no-strip-headers-footers` to keep), shared engines.

### Benchmark Snapshot / Benchmark 快照

We ran the parser against both a layout-heavy benchmark and a larger
document corpus. Here is the short version:

我们分别做了复杂版式评测和大规模文档评测。结果简要如下：

| Benchmark / 基准 | FinReportParser | Baseline / reference / 基线与参考 |
| :--- | ---: | ---: |
| **olmOCR-Bench overall / 总分** | **54.32%** | PyMuPDF 16.57% |
| **Large corpus, document accuracy / 大语料逐文档准确率** | **100% (407/407)** | 200 Chinese + 200 English PDFs / 中英文各 200 份 |
| **Large corpus, mean token recall / 平均 token 召回率** | **1.00** | 0 crashes · 0 failed documents / 0 崩溃 · 0 失败文档 |

On olmOCR-Bench, that is **+27.49 percentage points** over our initial run,
or about **3.3x the PyMuPDF score** on the same suite. The large-corpus result
uses strict per-document token matching; a table-bearing document must also
contain a table in the output.

在 olmOCR-Bench 上，这比我们的初始结果高 **27.49 个百分点**，约为
PyMuPDF 得分的 **3.3 倍**。大语料评测采用严格的逐文档 token 匹配，要求
包含表格的文档在输出中确实生成表格，而不只是保证进程不崩溃。

Details and reproduction commands are in the [benchmark breakdown](docs/bench/olmocr_bench_stage_summary.md)
and [large-corpus report](docs/bench/large_eval_summary.md). / 评测方法和复现命令见
[benchmark 分项结果](docs/bench/olmocr_bench_stage_summary.md) 与
[大语料报告](docs/bench/large_eval_summary.md)。

We leave Marker out of the headline comparison for now. The local run produced
only 20/512 candidate documents, so the resulting **6.61%** is not a fair
full-suite score. / Marker 暂不列入主要横向对比：本地运行只生成了 20/512
份候选文档，因此 **6.61%** 不是完整、公平的全量评测结果。

**Ideas from MinerU / Marker (not vendored code):** staged pipeline,
`--parse-method auto|txt|ocr`, multi-column `--reading-order columns`,
JSON `content_list` + optional `table_backend=mineru` CLI adapter. See
[docs/architecture.md](docs/architecture.md).

## Installation

### Python

Use `uv` to manage dependencies and install the package.

```bash
# Install core package
uv sync

# Optional extras
uv sync --extra vlm --extra mineru --extra openvino --extra smolvlm --extra paddle

# Recommended quality path (OCR tables + edge chart classify)
uv sync --extra edge
```

### Rust (lite core)

Requires a stable [Rust](https://rustup.rs) toolchain. From the repository root (Cargo workspace):

```bash
cargo test -p finreportparser
cargo build -p finreportparser --release
# binary: target/release/finreportparser-rs
```

Optional: `cargo install --path crates/finreportparser` installs `finreportparser-rs` on `PATH`.

### PaddlePaddle CPU (optional)

Paddle is **optional** (lazy import). For OCR and PP-StructureV3 table extraction
(supports PaddleOCR 2.x and 3.x APIs):

```bash
uv pip install paddlepaddle==3.2.0 -i https://www.paddlepaddle.org.cn/packages/stable/cpu/
uv sync --extra paddle
# Structure (PPStructureV3) needs paddlex OCR extras (also pulled by --extra paddle):
uv pip install "paddlex[ocr]"
```

Real OCR/structure/VLM smoke (when paddle is installed):

```bash
export FLAGS_enable_pir_api=0
uv run pytest tests/integration/test_paddle_real.py -v
```

On Paddle 3.2.0 with legacy model files, set:

```bash
export FLAGS_enable_pir_api=0
```

### Edge VLM / SmolVLM (optional)

```bash
uv sync --extra smolvlm   # SmolVLM only
uv sync --extra edge      # SmolVLM + paddle (recommended)
```

Default edge model: `HuggingFaceTB/SmolVLM-256M-Instruct` (lazy download).  
Override with `FINREPORTPARSER_EDGE_VLM_MODEL`.

## Doctor Command

```bash
uv run finreportparser doctor
```

Checks Python, PyMuPDF, paddleocr/paddlepaddle, transformers (SmolVLM), `llama-server` on PATH, free RAM, model_dir, OpenVINO/ONNX, HPI config, and prints the **effective balanced config**. Missing optional deps are warnings (exit 0). The `unlimited-ocr` backend is experimental.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for PR workflow and both stacks.

```bash
# Python
uv sync --extra dev
uv run ruff check src tests scripts
uv run mypy src/finreportparser
uv run pytest tests/unit tests/fusion tests/vlm -q

# Rust
cargo test -p finreportparser
```

CI runs **Python quality** and **Rust core** jobs on push/PR (see `.github/workflows/ci.yml`). Neither job requires Paddle/torch.

## Rust usage (lite)

```bash
cargo run -p finreportparser -- doctor
cargo run -p finreportparser -- parse tests/fixtures/sample_digital.pdf --out ./output
```

Output: `./output/<stem>/<stem>.md` and `.json` with YAML frontmatter, `<!-- page: N -->` markers, and text/table blocks. This path is analogous to Python `--profile lite` (no OCR/VLM/structure).

## Model Management

Models download lazily on first use. Pre-download:

```bash
./scripts/download_models.sh --dry-run
```

## Vertical evaluation (offline fixtures)

Defines what “good” means for this project and runs only the shipped parse path:

```bash
uv sync --extra dev
uv run python scripts/eval_vertical.py --profiles lite,balanced --out ./output/vertical_eval
# → vertical_metrics.json + vertical_summary.md
uv run pytest tests/integration/test_vertical_eval.py tests/unit/test_vertical_quality_gates.py -q
```

Details: [docs/vertical_eval.md](docs/vertical_eval.md).

## Smoke Testing

```bash
./scripts/smoke_real_sample.py
# CLI on digital fixture
uv run finreportparser parse tests/fixtures/sample_digital.pdf --profile lite --out ./output/cli_smoke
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

### VLM backend

```bash
# Fast + low load (default for digital PDFs — text layer tables)
uv run finreportparser parse report.pdf --profile lite --out ./output

# Production default (structure only if text tables weak)
uv run finreportparser parse report.pdf --profile balanced --out ./output

# Max quality (structure + edge VLM)
uv run finreportparser parse report.pdf --profile quality --out ./output

# Override VLM explicitly
uv run finreportparser parse report.pdf --profile balanced --vlm-backend edge
# backends: none | paddle_vl | smolvlm | edge | hybrid | llamacpp_http
```

Benchmark:

```bash
uv run python scripts/bench_profiles.py report.pdf --profiles lite,balanced --out ./bench_out
```

### Robustness features (v0.3)

| Feature | What it does |
| :--- | :--- |
| **Classify-first charts** | OCR prior + optional edge VLM; skip VLM when OCR is confident |
| **Table repair** | Glued header split, financial OCR phrase fixes, column realign |
| **Header/footer strip** | Geometry + pattern + cross-page frequency; toggle with `strip_headers_footers` / `--no-strip-headers-footers` |
| **Shared engines** | Load Paddle/VLM once per document (avoids OOM reload) |
| **Faster balanced** | Table pages skip VLM; cap charts/page; lazy image decode |

### Environment Variables

```bash
export FINREPORTPARSER_SAMPLE_DIR="path/to/samples"
export FLAGS_enable_pir_api=0   # Paddle 3.2.0 + legacy structure models
```

## Quality Modes

See [docs/quality_modes.md](docs/quality_modes.md). Summary:

| Mode | Text | OCR | Tables | VLM |
| :--- | :--- | :--- | :--- | :--- |
| `fast` | PyMuPDF | off | text heuristics | off |
| `balanced` | PyMuPDF + garbled detect | PaddleOCR when needed | PP-StructureV3 (if Paddle installed) | off by default |
| `max-quality` | same as balanced | same | Paddle and/or MinerU (optional) | chart backends via `--vlm-backend` |

Use the CLI flag form **`max-quality`** (hyphen), not `max_quality`.

## VLM backends

| Backend | Role | Requirements |
| :--- | :--- | :--- |
| `none` | No chart understanding | — |
| `paddle_vl` | OCR crops + structured chart description (type, layout-aware text) | paddleocr / Paddle |
| `smolvlm` | Lazy HF Hub SmolVLM-256M | `uv sync --extra smolvlm` |
| `llamacpp_http` | HTTP client to local OpenAI-compatible server | external `llama-server` + GGUF (e.g. MiniCPM-V) |

`paddle_vl` needs no cloud API or llama-server. `smolvlm` and `llama-server` degrade gracefully if missing.

## Benchmarks

### Current results / 当前结果

For the detailed breakdown, we track two complementary views of quality:

更详细的结果分为两条评测线：

- **Layout and extraction stress:** `olmOCR-Bench` overall **54.32%**, up from
  **26.83%** initially, with especially strong header/footer filtering at
  **92.06%** and table handling at **52.70%**.
- **Production-style corpus:** **407/407** non-exempt documents pass strict
  token-level checks on a 400-document Chinese/English corpus. There were no
  crashes, and mean token recall was **1.00**.

- **版式与抽取压力测试：** `olmOCR-Bench` 总分 **54.32%**，初始基线为
  **26.83%**；页眉页脚过滤达到 **92.06%**，表格处理达到 **52.70%**。
- **更接近生产环境的大语料：** 在 400 份中英文文档上，**407/407** 份非
  豁免文档通过严格 token 检查；全程 0 崩溃，平均 token 召回率 **1.00**。

The olmOCR-Bench score is a macro average across seven test files, while the
large-corpus score is based on per-document ground-truth matching. They are
different checks, so we report them separately.

olmOCR-Bench 分数是 7 个测试文件的宏平均，大语料分数则来自逐文档
ground-truth 匹配。两者关注点不同，因此分开报告。

### Strategy / KB corpus

```bash
FLAGS_enable_pir_api=0 uv run python scripts/benchmark_kb_real.py --mode fast
FLAGS_enable_pir_api=0 uv run python scripts/benchmark_kb_real.py --mode balanced
```

Indicative v0.2.0 numbers: KB **balanced** with Paddle → **table_blocks total 27** across the suite; **fast** success_rate ≥ 0.80.

### Annual-report corpus

Download (cninfo public API; PDFs gitignored under `data/annual/`):

```bash
uv run python scripts/download_annual_reports.py
# or --dry-run
```

Benchmark (ground truth: `data/annual/ground_truth.json`):

```bash
uv run python scripts/benchmark_annual.py --mode fast
uv run python scripts/benchmark_annual.py --mode fast --max-pages 5
FLAGS_enable_pir_api=0 uv run python scripts/benchmark_annual.py --mode balanced --max-pages 10
```

Honest metrics (Wave 3): annual **name** metric_recall ≈ **0.31** (8/26); value recall much lower due to unit/scale (元 / 百万元 / 亿元). max-quality path needs MinerU (`magic-pdf`) for the full advanced table route; mode naming ValidationError is fixed.

## Memory Co-residency Matrix

To run safely on a 16GB RAM machine, heavy models are not co-resident.

| Page Class | Allowed in RAM | Workers |
| :--- | :--- | :--- |
| Text-only / light OCR | PyMuPDF + PP-OCRv6_small | 2 |
| Table structure | PyMuPDF + PP-StructureV3 | 1 |
| VLM chart/flow | PyMuPDF + llama-server sidecar (or paddle_vl / smolvlm) | 2 (VLM shared) |
| MinerU table | MinerU subprocess | 1 |

## Development

```bash
FLAGS_enable_pir_api=0 uv run pytest tests/ -q
uv run ruff check src/finreportparser/
uv run mypy src/finreportparser/ --ignore-missing-imports   # advisory
```

## License

This project is licensed under the Apache-2.0 License.

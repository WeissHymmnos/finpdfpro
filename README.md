# FinReportParser

[English](#english) | [中文](#中文)

---

## English

**FinReportParser** is a CPU-first PDF parser designed for Chinese financial research reports, optimized for local execution on laptops.

**License:** [Apache-2.0](LICENSE) · **Architecture:** Python + Rust core · **Version:** v0.5.0

### Key Features

- **Dual-Engine Architecture**
  Combines a Rust core (`finreportparser-rs`) for fast digital text extraction with a Python stack for OCR and visual language model (VLM) processing.
- **Adaptive Routing**
  Evaluates page complexity dynamically. Plain text pages are parsed via PyMuPDF and rules, while complex pages containing tables, charts, or formulas are routed to PaddleOCR, DocLayout-YOLO, and Pix2Text.
- **Formula and Table Extraction**
  Uses DocLayout-YOLO for layout detection alongside a fallback rule engine and Pix2Text for LaTeX rendering. Supports merging cross-page tables and structural repair.
- **Local and CPU-First**
  Optimized for macOS and standard laptops. Uses a memory co-residency matrix to prevent Out-Of-Memory (OOM) errors on 16GB machines during heavy model execution.
- **Robustness and Error Handling**
  Includes post-processing filters (such as converting misclassified visual formulas back to plain text) and frequency-based header/footer removal.

### Stack Overview

| Stack | Role |
| :--- | :--- |
| **Python** | Handles `lite`, `balanced`, and `quality` profiles. Supports OCR, PP-StructureV3, and edge VLM. |
| **Rust** | Handles the lightweight path: digital text layer extraction and basic table parsing to Markdown/JSON. |

### Configuration Profiles

| Profile | Goal | Typical 36-page digital PDF |
| :--- | :--- | :--- |
| `lite` | Fast execution and low memory | ~1.7s, ~140MB RAM. Basic text and tables, no OCR/VLM. |
| `balanced` | Default production | Prioritizes text tables; activates structure models only on complex layouts; VLM disabled by default. |
| `quality` | Maximum extraction fidelity | Utilizes text tables, structure models, and edge VLM for complex charts. |

### Benchmark Results

| Benchmark | FinReportParser | Reference |
| :--- | ---: | ---: |
| **olmOCR-Bench overall** | **54.32%** | PyMuPDF 16.57% |
| **Document accuracy (400 document corpus)** | **100% (407/407)** | 200 Chinese + 200 English PDFs |
| **Mean token recall (400 document corpus)** | **1.00** | 0 crashes, 0 failed documents |

### Installation

We recommend using `uv` for dependency management.

```bash
uv sync --extra edge
```

**Parse a PDF:**
```bash
uv run finreportparser parse report.pdf --profile balanced --out ./output
```

**Memory Management:**
To ensure stability on 16GB systems, models are executed sequentially:

| Task | Models Loaded in RAM | Concurrency Limit |
| :--- | :--- | :--- |
| Text / Light OCR | PyMuPDF + PP-OCRv6_small | 2 workers |
| Table Structure | PyMuPDF + PP-StructureV3 | 1 worker |
| Chart Analysis (VLM) | PyMuPDF + llama-server (or paddle_vl) | 2 workers (shared VLM) |

---

## 中文

**FinReportParser** 是一个优先支持 CPU 执行的中文金融研报 PDF 解析器，专为在普通个人电脑上本地运行而优化。

**开源协议:** [Apache-2.0](LICENSE) · **架构:** Python + Rust 核心 · **版本:** v0.5.0

### 核心功能

- **双引擎架构**
  结合了用于快速提取数字文本的 Rust 核心（`finreportparser-rs`）和用于处理 OCR 及视觉大模型（VLM）的 Python 技术栈。
- **动态路由**
  动态评估页面复杂度。纯文本页面通过 PyMuPDF 和规则引擎解析，而包含表格、图表或公式的复杂页面会被自动路由至 PaddleOCR、DocLayout-YOLO 和 Pix2Text 处理。
- **公式与表格提取**
  使用 DocLayout-YOLO 进行版面分析，并结合后备规则引擎与 Pix2Text 进行 LaTeX 渲染。支持跨页表格的合并与结构修复。
- **本地与 CPU 优先**
  针对 macOS 和标准笔记本电脑进行了优化。采用内存隔离矩阵机制，避免在 16GB 内存设备上运行大模型时发生内存溢出（OOM）。
- **容错与异常处理**
  包含后处理过滤机制（例如将误判为公式的图文内容恢复为纯文本），以及基于词频统计的页眉页脚剔除功能。

### 技术栈说明

| 技术栈 | 职责 |
| :--- | :--- |
| **Python** | 支持 `lite`、`balanced` 和 `quality` 解析配置。处理 OCR、PP-StructureV3 及端侧 VLM。 |
| **Rust** | 负责轻量级解析路径：提取数字文本层与基础表格，并输出 Markdown 或 JSON。 |

### 解析配置 (Profiles)

| 配置项 | 目标 | 处理典型 36 页原生研报 PDF |
| :--- | :--- | :--- |
| `lite` | 快速执行与低内存占用 | 耗时约 1.7 秒，占用约 140MB 内存。仅提取文本和基础表格，不加载 OCR/VLM。 |
| `balanced` | 生产环境默认设置 | 优先使用纯文本表格；仅在排版复杂时激活结构模型；默认关闭 VLM。 |
| `quality` | 最大化信息提取精度 | 结合纯文本表格、结构模型及端侧 VLM 处理复杂图表。 |

### 评测结果

| 评测基准 | FinReportParser | 行业基线参考 |
| :--- | ---: | ---: |
| **olmOCR-Bench 版式总分** | **54.32%** | PyMuPDF 16.57% |
| **逐文档完整率 (400 份真实语料)** | **100% (407/407)** | 200 份中文 + 200 份英文研报 |
| **平均 token 召回率 (400 份真实语料)** | **1.00** | 0 崩溃，0 解析失败 |

### 安装使用

推荐使用 `uv` 进行依赖管理。

```bash
uv sync --extra edge
```

**解析单份 PDF:**
```bash
uv run finreportparser parse report.pdf --profile balanced --out ./output
```

**内存管理:**
为确保在 16GB 内存系统上的稳定性，模型采用串行化隔离运行：

| 任务 | 允许驻留内存的模型 | 并发限制 |
| :--- | :--- | :--- |
| 文本 / 轻量 OCR | PyMuPDF + PP-OCRv6_small | 2 进程 |
| 表格结构分析 | PyMuPDF + PP-StructureV3 | 1 进程 |
| 图文大模型 (VLM) | PyMuPDF + llama-server (或 paddle_vl) | 2 进程 (共享 VLM) |

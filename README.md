# FinReportParser

[English](#english) | [中文](#中文)

---

## English

**CPU-first Chinese financial research report PDF parser** — vertical open-source dual-stack for broker/digital PDFs on a laptop.

**License:** [Apache-2.0](LICENSE) · **Python** full product + **Rust** lite core · **v0.5.0**

### Key Features & Capabilities

- **🚀 Dual-Engine Architecture**
  Blends a lightweight, blazing-fast Rust core (`finreportparser-rs`) for digital text extraction with a robust Python stack for deep OCR and VLM processing. 
- **🧠 Adaptive Intelligent Routing**
  Dynamically assesses page complexity. Plain text pages are parsed in milliseconds using PyMuPDF and heuristics, while complex pages (tables, charts, formulas) are seamlessly routed to PaddleOCR, DocLayout-YOLO, and Pix2Text.
- **🧮 Precision Formula & Table Extraction**
  Leverages DocLayout-YOLO for layout detection, coupled with a hybrid heuristic fallback engine and LaTeX rendering (Pix2Text). Tables are structurally repaired and cross-page spans are gracefully merged.
- **💻 Local & CPU-First Design**
  Designed for macOS and local laptops. Enforces a strict memory co-residency matrix to ensure heavy vision models never cause Out-Of-Memory (OOM) errors on 16GB machines.
- **🛡️ Unmatched Robustness & Fallbacks**
  Integrates post-processing guardrails (e.g., downgrading hallucinated vision formulas back to plain text) and aggressive header/footer stripping based on cross-page frequency analysis.

### Stack Overview

| Stack | Role |
| :--- | :--- |
| **Python** | `lite` / `balanced` / `quality` profiles, text-layer tables, OCR, PP-StructureV3, edge VLM |
| **Rust** | OCR-free lite path: digital text layer → tables → markdown/JSON |

### Python Profiles

| Profile | Goal | Typical 36-page digital research PDF |
| :--- | :--- | :--- |
| `lite` | Fast + low RAM | ~1.7s, ~140MB RSS, text-layer tables, no OCR/VLM/Structure |
| `balanced` | Default production | text tables first; structure only if text weak; VLM off by default |
| `quality` | Max fidelity | text tables + structure + edge VLM charts |

### Benchmark Snapshot

| Benchmark | FinReportParser | Baseline / reference |
| :--- | ---: | ---: |
| **olmOCR-Bench overall** | **54.32%** | PyMuPDF 16.57% |
| **Large corpus, document accuracy** | **100% (407/407)** | 200 Chinese + 200 English PDFs |
| **Large corpus, mean token recall** | **1.00** | 0 crashes · 0 failed documents |

### Installation & Usage

Use `uv` to manage dependencies and install the package.

```bash
uv sync --extra edge
```

**Parse a PDF:**
```bash
uv run finreportparser parse report.pdf --profile balanced --out ./output
```

**Memory Management:**
To run safely on a 16GB RAM machine, heavy models are not co-resident.

| Page Class | Allowed in RAM | Workers |
| :--- | :--- | :--- |
| Text-only / light OCR | PyMuPDF + PP-OCRv6_small | 2 |
| Table structure | PyMuPDF + PP-StructureV3 | 1 |
| VLM chart/flow | PyMuPDF + llama-server (or paddle_vl / smolvlm) | 2 (VLM shared) |

---

## 中文

**CPU 优先的中文金融研报 PDF 解析器** — 为普通笔记本电脑打造的券商/数字研报开源双栈解析引擎。

**开源协议:** [Apache-2.0](LICENSE) · **Python** 全量功能 + **Rust** 极速核心 · **v0.5.0**

### 核心能力与优势

- **🚀 极致双擎架构**
  融合了极速的 Rust 核心（处理原生数字文本）与强大的 Python 栈（负责深度 OCR 与视觉大模型），实现速度与精度的完美平衡。
- **🧠 动态智能路由**
  动态评估页面复杂度。纯文本页面使用轻量级工具在毫秒内解析，而复杂的版式（表格、图表、长公式）则自动路由给 PaddleOCR、DocLayout-YOLO 和 Pix2Text 进行重型推理。
- **🧮 高精公式与表格重构**
  利用 DocLayout-YOLO 进行版面分析，结合混合启发式规则引擎与 LaTeX 渲染模型 (Pix2Text)，完美解决双栏排版下长公式撕裂问题；同时支持跨页表格自动拼接与结构修复。
- **💻 纯本地 CPU 优先设计**
  专为 macOS 和普通笔记本电脑打造。实施严格的内存驻留矩阵隔离，确保即使在 16GB 内存的机器上跑重型视觉大模型也绝不 OOM。
- **🛡️ 极致的异常回退与容错**
  内置了强大的后处理护栏（例如：自动识别并降级视觉模型将图表标题误判为公式的幻觉），并通过跨页频率分析实现激进且精准的页眉页脚剔除。

### 技术栈总览

| 技术栈 | 角色 |
| :--- | :--- |
| **Python** | 支持 `lite` / `balanced` / `quality` 配置，基于文本层的表格解析、OCR、PP-StructureV3、端侧 VLM |
| **Rust** | 无 OCR 的极速解析路径：纯数字文本提取 → 表格推断 → 输出 Markdown/JSON |

### 解析配置 (Profiles)

| 配置项 | 目标 | 处理典型 36 页原生研报 PDF |
| :--- | :--- | :--- |
| `lite` | 极速 + 低内存占用 | ~1.7秒, ~140MB 内存, 仅解析文本与基础表格，不加载 OCR/VLM |
| `balanced` | 生产环境默认推荐 | 优先使用纯文本表格；当排版破碎时才激活视觉结构分析；默认关闭大模型 |
| `quality` | 最大化信息保真度 | 文本表格 + 视觉结构分析 + 端侧 VLM 解析复杂图表 |

### 评测快照

| 评测基准 | FinReportParser | 行业基线参考 |
| :--- | ---: | ---: |
| **olmOCR-Bench 复杂版式总分** | **54.32%** | PyMuPDF 16.57% |
| **400份大语料，逐文档完整率** | **100% (407/407)** | 中英文各 200 份真实研报 |
| **大语料平均 token 召回率** | **1.00** | 全程 0 崩溃 · 0 失败文档 |

### 安装与使用

推荐使用 `uv` 来管理依赖。

```bash
uv sync --extra edge
```

**解析单份 PDF:**
```bash
uv run finreportparser parse report.pdf --profile balanced --out ./output
```

**极致内存隔离矩阵:**
为了在普通 16GB 内存的个人电脑上安全运行，我们设计了严格的串行化资源隔离：

| 页面特征 | 允许驻留内存的模型 | 最大并发进程 |
| :--- | :--- | :--- |
| 纯文本 / 轻量级 OCR | PyMuPDF + PP-OCRv6_small | 2 |
| 复杂表格解构 | PyMuPDF + PP-StructureV3 | 1 |
| 图表大模型理解 | PyMuPDF + llama-server (或 paddle_vl) | 2 (VLM 共享资源池) |

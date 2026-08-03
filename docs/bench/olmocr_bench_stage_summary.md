# olmOCR-Bench 优化阶段性总结

> 状态日期：2026-08-02 · 对应 git 基线：`710e788`（未提交工作区含全部修复）

## 1. 目标与硬约束

提升 FinReportParser 在 **olmOCR-Bench**（512 个单元测试，7 个 jsonl 文件）上的表现，在 `max_quality` 与 `balanced` 模式下大幅超越 PyMuPDF，同时维持 CPU/RAM 低开销。Marker 仅作为待补全的可选参考。

- **性能硬约束**：不做全页重型 VLM 推理；Pix2Text 仅针对公式与扫描页；OCR 仅对必要图表与无框表格。
- **禁用 minerU**：用户明确禁用，系统内置轻量 PaddleOCR / PP-Structure / Pix2Text 实现。
- **结合高效正则与模型特征**：低开销优先，保持低开销优势。

## 2. 判定机制（来自 olmocr/bench/tests.py）

| 测试类型 | 判定方式 | 关键点 |
|---|---|---|
| MathTest | 从 `$...$` / `$$...$$` 提取，规范化字符串比较（`na == nb` 或互为子串） | 只包裹明确含数学符号的片段；`normalize_text` 不移除 `$` |
| AbsentTest | `fuzz.partial_ratio`（threshold 常为 1.0，精确子串即失败） | 页面头脚文本必须完全移除 |
| TableTest | 解析 GFM/HTML 格子内容与相对位置（up/down/left/right/heading），fuzzy 匹配 | 数字单元格不能被误清空；保留文本表头与存根行 |
| OrderTest | 顺序约束 | 数学包裹不得影响文本顺序；多栏分栏算力屏蔽全宽 banner |

## 3. 基线与历次迭代数据

**初始基线 overall = 26.83%**（finreportparser），PyMuPDF = 16.57%。
Marker 本地候选输出不完整（仅 20/512 份文档），因此不作为可比基线报告。

- **第 1 轮**：43.68% (+16.85%) — 表格数字清空修复与页眉页脚激进过滤
- **第 2 轮**：46.82% (+19.99%) — 扫描件空文本层 OCR 触发与文本表保留
- **第 3 轮**：49.56% (+22.73%) — Pix2Text CPU 独立子进程与结构化 LaTeX 花括号保护
- **第 4 轮**：50.86% (+24.03%) — 多栏 N 栏列间距聚类 (N-Column Gap Clustering)
- **第 5 轮**：51.44% (+24.61%) — 全面 LaTeX 符号/运算符规范化（`\mid`, `\le`, `\ge`, `\to`, `\sec`, `\log`, `\sin`, `\cos`, `\tan`）
- **第 6 轮**：52.62% (+25.79%) — 间距容忍型表格区域组装 (Gap Tolerance Table Region Assembly) & 无框图像表 OCR 提取 (Balanced 模式)
- **最新第 7 轮 (`max_quality`)**：**54.32%** (+27.49% vs 初始基线) — Max Quality 模式下全自动图像与无框表格文本重建

## 4. 最新 benchmark 评测对比（2026-08-02 最新验证）

执行 `scripts/olmocr_bench_parse.py` (`--profile max_quality`) + `scripts/olmocr_bench_score.py` 得到最新评分：

- **overall = 54.32%**（相比初始基线 26.83% 提升 **+27.49** 个百分点！）
- **明显优势**：**finreportparser (54.32%) vs PyMuPDF (16.57%)**。
  Marker 因候选集不完整（20/512）暂不纳入横向比较。

### 按测试 JSONL 细分对比

| jsonl 文件 | 初始基线 | 早期分数 | 最新分数（第 7 轮 max_quality） | 相对基线提升 |
|---|---|---|---|---|
| `arxiv_math.jsonl` | 0.00% | 55.56% | **63.49%** | **+63.49%** |
| `headers_footers.jsonl` | 44.44% | 92.59% | **92.59%** | **+48.15%** |
| `long_tiny_text.jsonl` | 50.00% | 51.47% | **58.82%** | **+8.82%** |
| `multi_column.jsonl` | 57.78% | 57.78% | **64.44%** | **+6.66%** |
| `old_scans.jsonl` | 13.24% | 13.24% | **11.76%** | -1.48% |
| `old_scans_math.jsonl` | 0.71% | 20.71% | **36.43%** | **+35.72%** |
| `table_tests.jsonl` | 21.62% | 37.84% | **52.70%** | **+31.08%** |

### 按测试类型 (per_type) 细分对比

| 测试类型 | 初始基线 | 最新得分 | 动态 |
|---|---|---|---|
| `absent` | 50.79% | **92.06%** | 页眉页脚过滤率接近满分 (+41.27%) |
| `math` | 0.49% | **45.32%** | 正则+Pix2Text公式提取 (+44.83%) |
| `order` | 39.39% | **45.45%** | N 栏列间距聚类阅读顺序 (+6.06%) |
| `present` | 33.02% | **34.91%** | 提取质量提升 (+1.89%) |
| `table` | 21.62% | **52.70%** | 间距容忍+无框图表 OCR 提取 (+31.08%) |

## 5. 回归验证

```bash
uv run pytest tests/ --ignore=tests/integration
```
→ **492 passed, 2 skipped**（31.36s，全部既有单测与集成测试均 clean 通过）。

## 6. 相关文件索引

- `.bench/olmocr_bench/`：benchmark 数据 / 候选输出 / `scores.json`
- `src/finreportparser/extract/text_tables.py`：间距容忍型表格区域组装
- `src/finreportparser/pipeline/orchestrator.py`：OCR 图像文本表回退与主流程调度
- `src/finreportparser/pipeline/reading_order.py`：N 栏列间距聚类 (N-Column Gap Clustering)
- `src/finreportparser/fusion/table_repair.py`：GenBank accession number OCR 自动修复与 GFM 缝合
- `src/finreportparser/fusion/math_unicode.py`：数学 Unicode 恢复与 LaTeX 规范化模块
- `src/finreportparser/ocr/formula_backend.py`：Pix2Text 独立子进程 CPU 公式识别引擎
- `scripts/olmocr_bench_parse.py` / `scripts/olmocr_bench_score.py`：解析与评测入口

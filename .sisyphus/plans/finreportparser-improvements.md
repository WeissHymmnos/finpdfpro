# FinReportParser 改进计划

## TL;DR

> **目标**：把 FinReportParser 从 MVP 推进到具备真实竞争力的 CPU-first 中文券商研报解析器。
>
> **交付物**：
> - 真实券商研报 PDF 基准测试集与评估框架
> - 数值/单位解析、跨页表格合并、质量重处理等核心模块修复
> - VLM stub 替换、金融术语库扩展、内存矩阵落地、目录/图表理解等 P1/P2 增强
> - 端到端集成测试与真实回归证据
>
> **预计工作量**：Medium-Large（约 4 个 Wave，16 个实现任务 + 4 个最终验证任务）
> **并行执行**：YES — 每波 3-5 个独立任务
> **关键路径**：T1 基准语料 → T2 评估框架 → T4 数值正则 → T7 跨页表合并 → T8 VLM 替换 → T13 表语义模型 → F1-F4 最终验证

---

## Context

### 原始诉求
用户希望将 FinReportParser 的改进点转化为可执行的开发计划，以提升其在中文券商研报 PDF 解析上的速度、准确率与竞争力。

### 竞争评估结论
- 当前项目处于 MVP 阶段，文本/OCR/表格骨架可用，但 VLM、质量重处理、金融规则、内存矩阵等关键模块为 stub 或仅文档化。
- 与 MinerU2.5-Pro（95.75 OmniDocBench）、PaddleOCR-VL-1.5（94.93）等 VLM/混合方案相比，通用准确率落后；但在 CPU-only、规则驱动、金融指标提取的窄带场景有差异化潜力。

### Metis 审查要点（已纳入）
- 2 个“失败”测试实际为 2 个 skipped 测试（PaddleOCR 未安装），计划需明确处理。
- 所有改进必须依赖真实/可复现的基准语料，否则无法客观验证。
- 每个任务必须锁死“Must NOT Have”范围，防止范围膨胀（如 VLM 不要做成模型训练、术语扩展不要做成术语发现系统）。
- 不得改变 `types.py` 中 Pydantic 模型而不加迁移测试；不得将 PaddleOCR 设为核心依赖；不得引入网络调用单元测试。

---

## Work Objectives

### Core Objective
为 FinReportParser 建立可量化的真实券商研报解析能力，补齐关键 stub/死代码，并在 CPU 约束下实现可验证的准确率与效率提升。

### Concrete Deliverables
- `tests/fixtures/broker/`：5-10 份真实或匿名化的券商研报 PDF 与对应 ground-truth JSON
- `tests/integration/test_benchmark.py`：基准测试入口，输出 TEDS、metric recall、unit accuracy
- `src/finreportparser/fusion/rules_numbers.py`：修复后的数值正则
- `src/finreportparser/fusion/quality.py`：可用的低置信度重处理逻辑
- `src/finreportparser/fusion/tables_cross_page.py`：稳定的跨页表格合并
- `src/finreportparser/vlm/paddle_vl.py` 与 `src/finreportparser/vlm/registry.py`：非 stub 的 VLM 提供器
- `src/finreportparser/fusion/terms.py`：扩展后的术语库（≥50 项）
- `src/finreportparser/utils/memory.py`：真正落地的内存共生矩阵限制
- `src/finreportparser/extract/toc.py`：基于 PyMuPDF 书签的目录提取
- `src/finreportparser/pipeline/page_router.py`：降低误报的图表检测
- 更新后的 `tests/unit/` 与 `tests/integration/`，最终回归目标：91 通过 / 0 失败（或 89 通过 / 2 skipped 当 PaddleOCR 未安装）

### Definition of Done
- [ ] 每项任务均通过 `pytest tests/ -x -q`
- [ ] 基准测试框架可运行并输出量化指标
- [ ] 最终 Wave F1-F4 全部 APPROVE 并获得用户显式 okay

### Must Have
- 真实/可复现的基准语料与评估框架
- 数值/单位解析、跨页表合并、质量重处理修复
- VLM 提供器不再是 NullVLM stub
- 扩展后的金融术语库与回归测试
- 内存矩阵在代码层面可验证（至少 worker 限制与模型卸载）

### Must NOT Have (Guardrails)
- 不得引入模型训练或微调
- 不得将 PaddleOCR/PaddlePaddle 设为核心依赖（保持可选）
- 不得改变 `types.py` 中 Pydantic 模型而不加迁移测试
- 不得将 VLM 任务扩展为通用多模态理解系统
- 不得引入需要网络连接的单元测试
- 不得将术语扩展扩展为自动术语发现/NLP 系统
- 不得要求“用户手动验证”作为验收条件

---

## Verification Strategy (MANDATORY)

> **ZERO HUMAN INTERVENTION** — 所有验证由执行 agent 完成，不允许任何需要人工点击/查看的验收条件。

### Test Decision
- **Infrastructure exists**: YES（已存在 pytest，91 个测试）
- **Automated tests**: YES (Tests-after)
- **Framework**: pytest
- **Regression gate**: `pytest tests/ -x -q` 必须在每项任务后通过

### QA Policy
每项任务必须包含 agent-executed QA scenarios。证据保存到 `.sisyphus/evidence/task-{N}-{scenario-slug}.{ext}`。
- **Library/Module**: 使用 Bash (`bun`/`python` REPL 或 pytest) 验证函数输出
- **CLI/TUI**: 使用 `interactive_bash` (tmux) 运行命令，验证输出与退出码
- **API/Backend**: 使用 Bash (curl) 或 pytest
- **Frontend/UI**: 本项目无 UI，不适用

---

## Execution Strategy

### Parallel Execution Waves

```
Wave 1 (P0 基础 — 必须先完成):
├── T1: 获取/生成基准券商研报语料
├── T2: 构建基准评估框架（TEDS / metric recall / unit accuracy）
└── T3: 为数值解析建立 golden-file 回归测试

Wave 2 (P0 核心修复 — 可并行):
├── T4: 修复数值/单位正则（逗号、括号负值、中文顿号、空格）
├── T5: 实现 reprocess_low_conf 低置信度重处理
├── T6: 启用或移除 check_table_sum_consistency（结束死代码）
└── T7: 修复跨页表格合并（表头规范化、多页迭代、非表块隔离）

Wave 3 (P1 增强 — 可并行):
├── T8: 替换 VLM stub（PaddleVL / smolvlm）为可工作提供器
├── T9: 扩展金融术语库至 ≥50 项并加回归测试
├── T10: 落地内存共生矩阵（worker 限制 + 模型卸载监控）
├── T11: 基于 PyMuPDF 书签的目录提取
└── T12: 改进图表检测，降低 false positive

Wave 4 (P2 进阶 — 可并行):
├── T13: 集成表格语义模型/后端（增强结构理解）
├── T14: 通过 VLM 实现图表语义理解（ChartMeta）
├── T15: 添加端到端真实券商研报集成测试
└── T16: 修复 smoke 测试硬编码路径

Wave FINAL (最终验证):
├── F1: 计划合规审计 (oracle)
├── F2: 代码质量审查 (unspecified-high)
├── F3: 真实 QA 回归 (unspecified-high)
└── F4: 范围保真检查 (deep)
→ 汇总结果 → 用户显式 okay
```

### Dependency Matrix

| Task | Depends On | Blocks |
|------|------------|--------|
| T1 | - | T2, T3, T15, F3 |
| T2 | T1 | T4, T7, T9, T12, T15 |
| T3 | T1 | T4 |
| T4 | T2, T3 | - |
| T5 | T2 | - |
| T6 | T2 | - |
| T7 | T2 | T13 |
| T8 | - | T14 |
| T9 | T2 | - |
| T10 | - | - |
| T11 | - | - |
| T12 | T2 | - |
| T13 | T7 | - |
| T14 | T8 | - |
| T15 | T1, T2 | - |
| T16 | - | - |
| F1-F4 | T1-T16 | - |

### Agent Dispatch Summary

- **Wave 1**: 3 任务 — `unspecified-high`（T1 语料）, `quick`（T2 框架）, `quick`（T3 golden-file）
- **Wave 2**: 4 任务 — `deep`（T4 正则）, `deep`（T5 质量重处理）, `quick`（T6 死代码）, `deep`（T7 跨页合并）
- **Wave 3**: 5 任务 — `deep`（T8 VLM）, `quick`（T9 术语）, `unspecified-high`（T10 内存）, `quick`（T11 目录）, `quick`（T12 图表检测）
- **Wave 4**: 4 任务 — `unspecified-high`（T13 表语义）, `deep`（T14 图表理解）, `unspecified-high`（T15 集成测试）, `quick`（T16 smoke 路径）
- **FINAL**: 4 任务 — `oracle`, `unspecified-high`, `unspecified-high`, `deep`

---

## TODOs

- [x] 1. 获取/生成基准券商研报语料

  **What to do**:
  - 准备 5-10 份真实或匿名化的中文券商研报 PDF，放入 `tests/fixtures/broker/`。
  - 为每份 PDF 编写 ground-truth JSON，标注：表格数量、关键财务指标（营收、归母净利润、ROE、PE 等）、单位、跨页表格位置、目录条目。
  - 如果无法获得真实 PDF，使用 `scripts/generate_fixtures.py` 生成更逼真的合成 PDF（多栏、表格、图表占位）。
  - 所有语料必须可离线使用，不得依赖外部网络。

  **Must NOT do**:
  - 不得收集含有未授权敏感信息的 PDF
  - 不得将语料做成需要人工标注才能使用的形式
  - 不得扩展为通用文档语料库

  **Recommended Agent Profile**:
  - **Category**: `unspecified-high`
  - **Reason**: 需要判断语料合法性、可复现性与标注格式
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 1 (T1, T2, T3)
  - **Blocks**: T2, T3, T15, F3
  - **Blocked By**: None

  **References**:
  - `scripts/generate_fixtures.py` — 现有合成 PDF 生成脚本
  - `tests/integration/.gitkeep` — 集成测试目录占位
  - `src/finreportparser/types.py` — 了解输出数据结构以便标注 ground-truth

  **Acceptance Criteria**:
  - [ ] `tests/fixtures/broker/` 存在至少 5 个 PDF 和 5 个 JSON ground-truth 文件
  - [ ] 每个 JSON 包含 `tables`, `metrics`, `toc` 字段
  - [ ] `pytest tests/integration/test_benchmark.py --collect-only` 能发现测试（即使此时测试逻辑为空）

  **QA Scenarios**:
  ```
  Scenario: 语料目录可被发现
    Tool: Bash (ls)
    Preconditions: 无
    Steps:
      1. ls tests/fixtures/broker/
    Expected Result: 至少 5 个 .pdf 文件和 5 个 .json 文件
    Evidence: .sisyphus/evidence/task-1-corpus-list.txt
  ```

  **Commit**: YES
  - Message: `chore(benchmark): add broker pdf fixtures and ground truth`
  - Files: `tests/fixtures/broker/*`

- [x] 2. 构建基准评估框架（TEDS / metric recall / unit accuracy）

  **What to do**:
  - 在 `tests/integration/test_benchmark.py` 中实现评估入口：
    - `test_benchmark_teds()`：将提取的 Markdown 表格与 ground-truth 对比，计算 TEDS（可用 `tree_edit_distance` 或简化版 cell-level 匹配）。
    - `test_benchmark_metric_recall()`：统计关键指标（营收、归母净利润、ROE、PE 等）的召回率。
    - `test_benchmark_unit_accuracy()`：检查数值单位是否正确（亿元 vs 万元 vs %）。
  - 输出 JSON 报告到 `.sisyphus/evidence/benchmark-report.json`。
  - 如果完整 TEDS 计算太重，先用 cell-level 相似度作为 proxy，并在文档中标注为 proxy。

  **Must NOT do**:
  - 不得引入需要 GPU 或外部 API 的评估步骤
  - 不得把评估框架做成通用 Benchmark-as-a-Service
  - 不得在评估中使用 golden 答案之外的 PDF

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: 主要是测试代码与 JSON 对比逻辑
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 1 (T1, T2, T3)
  - **Blocks**: T4, T7, T9, T12, T15, F3
  - **Blocked By**: T1

  **References**:
  - `tests/unit/test_fusion.py` — 现有断言风格
  - `src/finreportparser/fusion/metrics.py` — 指标提取逻辑
  - `src/finreportparser/fusion/tables_cross_page.py` — 表格输出结构

  **Acceptance Criteria**:
  - [ ] `pytest tests/integration/test_benchmark.py -v` 运行成功
  - [ ] 输出 JSON 报告包含 `teds`, `metric_recall`, `unit_accuracy` 字段
  - [ ] 当基准语料为空或不存在时，测试优雅跳过并给出提示

  **QA Scenarios**:
  ```
  Scenario: 评估框架可运行
    Tool: Bash (pytest)
    Preconditions: T1 已完成
    Steps:
      1. pytest tests/integration/test_benchmark.py -v
    Expected Result: 测试收集成功，至少 3 个 benchmark 测试存在，0 失败
    Evidence: .sisyphus/evidence/task-2-benchmark-run.txt
  ```

  **Commit**: YES
  - Message: `test(benchmark): add benchmark harness for teds, metric recall, unit accuracy`
  - Files: `tests/integration/test_benchmark.py`, `pyproject.toml` (if new deps)

- [x] 3. 为数值解析建立 golden-file 回归测试

  **What to do**:
  - 在 `tests/unit/test_rules_numbers.py` 中新增 golden-file 测试：
    - 创建 `tests/fixtures/golden_numbers.json`，包含输入字符串与期望的 `NumberSpan` 列表。
    - 覆盖当前失败案例：`1,234.56万元`、`（100.50）`、`1、000元`、` 12.3 %`、`—`。
  - 先记录当前行为（即使错误），作为后续 T4 的 before/after 对比基线。
  - 不要修改 `rules_numbers.py` 的实现，只做测试和 golden-file。

  **Must NOT do**:
  - 不得提前修复正则（留给 T4）
  - 不得引入未使用的依赖

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: 纯测试与 JSON 文件
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 1 (T1, T2, T3)
  - **Blocks**: T4
  - **Blocked By**: None

  **References**:
  - `src/finreportparser/fusion/rules_numbers.py:7-10` — `NUMBER_PATTERN`
  - `src/finreportparser/types.py` — `NumberSpan` 结构
  - `tests/unit/test_fusion.py` — 现有测试风格

  **Acceptance Criteria**:
  - [ ] `tests/unit/test_rules_numbers.py` 存在并运行成功
  - [ ] `tests/fixtures/golden_numbers.json` 包含至少 15 个用例
  - [ ] `pytest tests/unit/test_rules_numbers.py -v` 通过（允许当前某些用例失败并标记为 xfail 或记录为基线）

  **QA Scenarios**:
  ```
  Scenario: golden-file 测试存在
    Tool: Bash (pytest)
    Preconditions: 无
    Steps:
      1. pytest tests/unit/test_rules_numbers.py -v
    Expected Result: 测试文件被收集，golden_numbers.json 可加载
    Evidence: .sisyphus/evidence/task-3-golden-file.txt
  ```

  **Commit**: YES
  - Message: `test(rules): golden-file regression for number parsing`
  - Files: `tests/unit/test_rules_numbers.py`, `tests/fixtures/golden_numbers.json`

- [x] 4. 修复数值/单位正则（逗号、括号负值、中文顿号、空格）

  **What to do**:
  - 修改 `src/finreportparser/fusion/rules_numbers.py` 中的 `NUMBER_PATTERN` 与 `parse_numbers()`：
    - 支持千分位逗号：`1,234.56` → `1234.56`
    - 支持会计括号负值：`（100.50）` → `-100.50`
    - 支持中文顿号：`1、000` → `1000`（可选，但需明确处理）
    - 支持 `%` 前空格：`12.3 %` → `12.3%`
    - 支持 `—` / `–` / `N/A` 标记为缺失值
  - 确保 `NumberSpan.value` 为 float，`NumberSpan.unit` 保持单位字符串。
  - 所有 golden-file 用例（T3）必须通过；如果某些用例语义有争议，在 JSON 中更新期望并记录原因。

  **Must NOT do**:
  - 不得引入 NLP 或上下文感知解析
  - 不得改变 `NumberSpan` Pydantic 模型字段
  - 不得支持超出财务常用范围的数字格式（如印度 lakh）

  **Recommended Agent Profile**:
  - **Category**: `deep`
  - **Reason**: 正则边界复杂，容易误伤页码/脚注
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 2 (T4, T5, T6, T7)
  - **Blocks**: - (T4 可独立)
  - **Blocked By**: T2, T3

  **References**:
  - `src/finreportparser/fusion/rules_numbers.py:7-36` — 当前正则与解析函数
  - `src/finreportparser/fusion/metrics.py:7-19` — 也使用 `NumberSpan`
  - `tests/unit/test_fusion.py` — 现有 number 测试
  - `tests/fixtures/golden_numbers.json` — T3 基线

  **Acceptance Criteria**:
  - [ ] `pytest tests/unit/test_rules_numbers.py` 全部通过
  - [ ] `pytest tests/unit/test_fusion.py` 通过（0 回归）
  - [ ] 基准评估中 `unit_accuracy` 相对当前版本有提升

  **QA Scenarios**:
  ```
  Scenario: 修复后的正则覆盖常见金融数字格式
    Tool: Bash (python -c)
    Preconditions: 修改 rules_numbers.py 后
    Steps:
      1. python -c "from finreportparser.fusion.rules_numbers import parse_numbers; print(parse_numbers('营业收入（1,234.56）万元'))"
    Expected Result: 输出包含 value=-1234.56, unit='万元'
    Evidence: .sisyphus/evidence/task-4-number-regex.txt
  ```

  **Commit**: YES
  - Message: `fix(rules): support commas, accounting parentheses, cjk punctuation in number parsing`
  - Files: `src/finreportparser/fusion/rules_numbers.py`, `tests/unit/test_rules_numbers.py`

- [x] 5. 实现 reprocess_low_conf 低置信度重处理

  **What to do**:
  - 当前 `src/finreportparser/fusion/quality.py:4-5` 是 `return doc` 空实现。
  - 实现具体逻辑：
    - 当 `low_conf_count > 10` 时，对低置信度 block 重新 OCR（调用 `OcrEngine.extract`）或重新走页面路由指定的处理路径。
    - 仅重处理置信度低于阈值的 block，不碰高置信度 block。
    - 设置最大迭代次数（如 1 次），避免无限循环。
    - 如果外部依赖（PaddleOCR/VLM）不可用，降级为记录警告并返回原文档。
  - 更新 `orchestrator.py` 使其真正使用 `reprocess_low_conf` 的返回值（当前代码调用但忽略结果）。

  **Must NOT do**:
  - 不得构建完整的质量评分系统
  - 不得修改页面路由阈值
  - 不得在没有可用 OCR 时崩溃

  **Recommended Agent Profile**:
  - **Category**: `deep`
  - **Reason**: 需要理解 orchestrator 数据流与错误处理
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 2 (T4, T5, T6, T7)
  - **Blocks**: - (T5 可独立)
  - **Blocked By**: T2

  **References**:
  - `src/finreportparser/fusion/quality.py:1-32` — 当前质量模块
  - `src/finreportparser/pipeline/orchestrator.py:134-164` — 调用 quality 的位置
  - `src/finreportparser/ocr/paddle_ocr.py` — `OcrEngine.extract` 接口
  - `src/finreportparser/types.py` — `BlockResult` 含 confidence 字段

  **Acceptance Criteria**:
  - [ ] `reprocess_low_conf` 不再是空实现
  - [ ] 新增测试：低置信度 block 被重处理，高置信度 block 不变
  - [ ] 缺少 PaddleOCR 时，函数返回原文档并记录 warning
  - [ ] `pytest tests/unit/test_fusion.py` 通过

  **QA Scenarios**:
  ```
  Scenario: 低置信度 block 触发重处理
    Tool: Bash (pytest)
    Preconditions: 存在低置信度 block fixture
    Steps:
      1. pytest tests/unit/test_quality.py::test_reprocess_low_conf -v
    Expected Result: 低置信度 block 的 text 改变，高置信度 block 不变
    Evidence: .sisyphus/evidence/task-5-quality-reprocess.txt
  ```

  **Commit**: YES
  - Message: `fix(quality): implement low-confidence block reprocessing`
  - Files: `src/finreportparser/fusion/quality.py`, `src/finreportparser/pipeline/orchestrator.py`, `tests/unit/test_quality.py`

- [x] 6. 启用或移除 check_table_sum_consistency（结束死代码）

  **What to do**:
  - 当前 `src/finreportparser/fusion/rules_numbers.py:38-39` 的 `check_table_sum_consistency` 仅被测试引用，从未在生成流程中调用。
  - 方案 A（推荐）：在跨页表合并或表格提取后调用它，验证行分项之和与合计行的差异；超出阈值时标记为 `warning` 而非抛错。
  - 方案 B：如果无法确定调用点，彻底移除该函数及其测试，避免死代码误导。
  - 必须选择一个方案，并在 `quality.py` 或 `tables_cross_page.py` 中留下调用点。

  **Must NOT do**:
  - 不得同时保留函数和“未来再用”的注释
  - 不得让它在表格结构不稳定时阻塞整个流程

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: 决策清晰后改动小
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 2 (T4, T5, T6, T7)
  - **Blocks**: - (T6 可独立)
  - **Blocked By**: T2

  **References**:
  - `src/finreportparser/fusion/rules_numbers.py:38-39`
  - `tests/unit/test_fusion.py` — 现有调用测试
  - `src/finreportparser/fusion/tables_cross_page.py:49` — 潜在调用点

  **Acceptance Criteria**:
  - [ ] 函数要么有生产调用点，要么被删除
  - [ ] 删除时同步删除相关测试；启用时同步新增集成测试
  - [ ] `pytest tests/unit/test_fusion.py` 通过

  **QA Scenarios**:
  ```
  Scenario: 表格求和一致性检查生效或函数已删除
    Tool: Bash (grep)
    Preconditions: 完成改动
    Steps:
      1. grep -R "check_table_sum_consistency" src/
    Expected Result: 要么在 production 路径出现调用，要么在 src/ 中无结果
    Evidence: .sisyphus/evidence/task-6-sum-consistency.txt
  ```

  **Commit**: YES
  - Message: `refactor(fusion): wire or remove check_table_sum_consistency`
  - Files: `src/finreportparser/fusion/rules_numbers.py`, `src/finreportparser/fusion/tables_cross_page.py` 或 `tests/unit/test_fusion.py`

- [x] 7. 修复跨页表格合并（表头规范化、多页迭代、非表块隔离）

  **What to do**:
  - 修改 `src/finreportparser/fusion/tables_cross_page.py`：
    - 表头比较前先规范化：去除首尾空格、统一空格数量、去除 Markdown 格式化差异。
    - 支持 3+ 页连续表格：循环合并直到没有可合并的相邻页。
    - 中间出现非表块时，跳过非表块继续寻找后续表格页（可选，视复杂度而定）。
    - 如果列数不一致，记录 warning 并跳过合并。
  - 在 `tests/unit/test_fusion.py` 中新增：表头仅空格差异、3 页连续、列数不一致的测试。
  - 使用 T2 的评估框架测量跨页表格 TEDS 改善。

  **Must NOT do**:
  - 不得引入表格 schema 推理或语义理解
  - 不得改变非表块的处理语义（只合并表格块）

  **Recommended Agent Profile**:
  - **Category**: `deep`
  - **Reason**: 字符串比较与多页状态机容易出错
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 2 (T4, T5, T6, T7)
  - **Blocks**: T13
  - **Blocked By**: T2

  **References**:
  - `src/finreportparser/fusion/tables_cross_page.py:49` — 当前 `header1 == header2`
  - `src/finreportparser/output/markdown.py` — 表头文本格式
  - `tests/unit/test_fusion.py` — 现有合并测试

  **Acceptance Criteria**:
  - [ ] `header1 == header2` 被替换为规范化后的比较
  - [ ] 3 页连续表格合并后总行数等于各页行数之和
  - [ ] 列数不一致时不合并且不抛错
  - [ ] 基准评估中跨页表格指标改善

  **QA Scenarios**:
  ```
  Scenario: 表头仅空格差异的跨页表格合并成功
    Tool: Bash (pytest)
    Preconditions: 创建 3 页合成表格 fixture
    Steps:
      1. pytest tests/unit/test_fusion.py::test_cross_page_merge_whitespace -v
    Expected Result: 合并后表格行数 = 各页数据行数之和
    Evidence: .sisyphus/evidence/task-7-cross-page-merge.txt
  ```

  **Commit**: YES
  - Message: `fix(tables): normalize headers and iterate multi-page cross-page table merge`
  - Files: `src/finreportparser/fusion/tables_cross_page.py`, `tests/unit/test_fusion.py`

- [x] 8. 替换 VLM stub（PaddleVL / smolvlm）为可工作提供器

  **What to do**:
  - 实现 `src/finreportparser/vlm/paddle_vl.py`：封装 PaddleOCR-VL 或 Qwen2-VL 的本地推理，提供 `describe_image()` 与 `extract_mermaid()`。
  - 修改 `src/finreportparser/vlm/registry.py`：让 `smolvlm` 返回真正的提供器（可复用 `llamacpp_http.py` 的 HTTP 客户端模式或选择现有可运行后端）。
  - 如果本地 VLM 模型不可用，保持 graceful fallback：返回 `NullVLM` 但记录明确警告，不静默失败。
  - 保持 `llamacpp_http.py` 和 `sidecar.py` 不被破坏；如无需改动，不要动它们。
  - 所有测试必须 mocked，不依赖真实 GPU/llama-server。

  **Must NOT do**:
  - 不得引入模型训练或微调
  - 不得将 VLM 扩展为通用视觉理解系统
  - 不得改变现有 `BaseVLMProvider` 协议

  **Recommended Agent Profile**:
  - **Category**: `deep`
  - **Reason**: 协议实现、HTTP 客户端、mock 测试都较复杂
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 3 (T8, T9, T10, T11, T12)
  - **Blocks**: T14
  - **Blocked By**: None

  **References**:
  - `src/finreportparser/vlm/null_provider.py` — NullVLM 基类
  - `src/finreportparser/vlm/llamacpp_http.py` — 唯一可工作的提供器模式
  - `src/finreportparser/vlm/registry.py` — 注册表
  - `src/finreportparser/vlm/sidecar.py` — llama-server 生命周期
  - `tests/vlm/test_llamacpp_http.py` — mock 测试风格

  **Acceptance Criteria**:
  - [ ] `PaddleVLProvider` 不再是 `class ...(NullVLM): pass`
  - [ ] `smolvlm` 注册不再返回 `NullVLM()`
  - [ ] 新增 `tests/vlm/test_paddle_vl.py` 和 `tests/vlm/test_smolvlm.py`，用 mock 验证非空返回
  - [ ] `pytest tests/vlm/ -v` 通过

  **QA Scenarios**:
  ```
  Scenario: PaddleVL 提供器返回非空图表描述
    Tool: Bash (pytest)
    Preconditions: 实现 PaddleVLProvider
    Steps:
      1. pytest tests/vlm/test_paddle_vl.py::test_describe_image_returns_chart_meta -v
    Expected Result: chart_type 不为 "unknown"，描述非空
    Evidence: .sisyphus/evidence/task-8-paddle-vl.txt
  ```

  **Commit**: YES
  - Message: `feat(vlm): replace PaddleVL and smolvlm stubs with working providers`
  - Files: `src/finreportparser/vlm/paddle_vl.py`, `src/finreportparser/vlm/registry.py`, `tests/vlm/test_paddle_vl.py`, `tests/vlm/test_smolvlm.py`

- [x] 9. 扩展金融术语库至 ≥50 项并加回归测试

  **What to do**:
  - 扩展 `src/finreportparser/fusion/terms.py` 中的 `TERM_ALIASES`：
    - 财务三表：营业收入、营业成本、毛利润、归母净利润、扣非净利润、总资产、总负债、净资产、经营现金流、投资现金流、筹资现金流
    - 盈利能力：毛利率、净利率、ROE、ROA、ROIC、EPS、基本每股收益、稀释每股收益
    - 偿债能力：资产负债率、流动比率、速动比率、利息保障倍数、有息负债率
    - 成长指标：营收 YoY、归母净利润 YoY、毛利 YoY
    - 估值：PE、PE_TTM、PB、PS、EV/EBITDA、股息率
    - 经营指标：存货周转率、应收账款周转率、总资产周转率、净现比、资本开支
  - 确保长别名（如“归属于上市公司股东的扣除非经常性损益的净利润”）正确映射到“扣非净利润”。
  - 在 `tests/unit/test_fusion.py` 中新增参数化测试，覆盖所有术语。

  **Must NOT do**:
  - 不得从文本中自动发现术语（保持静态词典）
  - 不得改变 `canonicalize_term()` 的签名或返回类型

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: 主要是静态数据扩展与测试
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 3 (T8, T9, T10, T11, T12)
  - **Blocks**: - (T9 可独立)
  - **Blocked By**: T2

  **References**:
  - `src/finreportparser/fusion/terms.py` — 当前 15 项术语
  - `src/finreportparser/fusion/metrics.py` — 引用术语库
  - `tests/unit/test_fusion.py` — 现有术语测试

  **Acceptance Criteria**:
  - [ ] `terms.py` 中至少 50 个 canonical term
  - [ ] 每个 canonical term 至少 1 个别名
  - [ ] 参数化测试覆盖全部术语，0 失败
  - [ ] 基准评估中 metric recall 提升

  **QA Scenarios**:
  ```
  Scenario: 扩展术语库全部可映射
    Tool: Bash (pytest)
    Preconditions: 更新 terms.py
    Steps:
      1. pytest tests/unit/test_fusion.py::test_canonicalize_terms -v
    Expected Result: 50+ 个术语全部映射正确
    Evidence: .sisyphus/evidence/task-9-terms-expanded.txt
  ```

  **Commit**: YES
  - Message: `feat(fusion): expand financial term glossary to 50+ terms`
  - Files: `src/finreportparser/fusion/terms.py`, `tests/unit/test_fusion.py`

- [x] 10. 落地内存共生矩阵（worker 限制 + 模型卸载监控）

  **What to do**:
  - 在 `src/finreportparser/utils/memory.py` 中实现：
    - `enforce_memory_matrix(page_class, currently_loaded_models)`：根据 README 的矩阵决定是否允许加载新模型。
    - 在加载 PaddleOCR/Structure/MinerU 之前检查当前 RAM 和已加载模型，必要时先卸载其他模型。
    - `recommended_workers()` 在 `pipeline/orchestrator.py` 和 `batch/runner.py` 中被实际调用。
  - 添加单元测试模拟模型加载/卸载与 worker 数限制。
  - 不要求完美，但至少做到：表格页只分配 1 worker，文本页不超过 2 worker，VLM 页共享侧载。

  **Must NOT do**:
  - 不得引入重量级系统监控（如 psutil 的进程树扫描）作为核心依赖
  - 不得改变默认配置模式（fast/balanced/max-quality）

  **Recommended Agent Profile**:
  - **Category**: `unspecified-high`
  - **Reason**: 需要理解并发模型、内存、配置交互
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 3 (T8, T9, T10, T11, T12)
  - **Blocks**: - (T10 可独立)
  - **Blocked By**: None

  **References**:
  - `src/finreportparser/utils/memory.py` — 当前只有 gc.collect()
  - `src/finreportparser/pipeline/orchestrator.py:31-38` — `recommended_workers` 死代码
  - `src/finreportparser/batch/runner.py:48-69` — 当前 worker 逻辑
  - `docs/architecture.md` 与 `README.md` — 内存共生矩阵文档

  **Acceptance Criteria**:
  - [ ] `recommended_workers()` 被 orchestrator 或 runner 调用
  - [ ] 新增测试：表格页分配 1 worker，文本页 ≤2 worker
  - [ ] 模型卸载测试：加载 Structure 前卸载 OCR 模型（或记录卸载事件）
  - [ ] `pytest tests/unit/test_orchestrator.py` 与 `tests/unit/test_runner.py` 通过

  **QA Scenarios**:
  ```
  Scenario: 表格页只分配 1 worker
    Tool: Bash (pytest)
    Preconditions: 实现 worker 控制
    Steps:
      1. pytest tests/unit/test_memory.py::test_table_page_gets_one_worker -v
    Expected Result: TABLE_CANDIDATE 返回 1
    Evidence: .sisyphus/evidence/task-10-memory-matrix.txt
  ```

  **Commit**: YES
  - Message: `feat(memory): enforce memory co-residency matrix and worker limits`
  - Files: `src/finreportparser/utils/memory.py`, `src/finreportparser/pipeline/orchestrator.py`, `src/finreportparser/batch/runner.py`, `tests/unit/test_memory.py`

- [x] 11. 基于 PyMuPDF 书签的目录提取

  **What to do**:
  - 新增 `src/finreportparser/extract/toc.py`：
    - `extract_toc(doc_path)` 调用 PyMuPDF `doc.get_toc()`，返回 `List[Tuple[int, str, int]]` 或封装为 `TocEntry` Pydantic 列表。
    - 如果 PDF 无书签，返回空列表而不报错。
  - 在 `src/finreportparser/pipeline/orchestrator.py` 中调用，结果写入 `DocumentResult.toc`（如类型中不存在，需最小化扩展 `types.py` 并加迁移测试）。
  - 在 `output/markdown.py` 或 `output/json_writer.py` 中输出目录。
  - 新增测试：有书签 PDF 与无书签 PDF 两种情况。

  **Must NOT do**:
  - 不得从内容中推断标题层级（只读取已有书签）
  - 不得改变 PDF 打开方式

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: PyMuPDF 已提供 API，改动局部
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 3 (T8, T9, T10, T11, T12)
  - **Blocks**: - (T11 可独立)
  - **Blocked By**: None

  **References**:
  - PyMuPDF 官方文档：`doc.get_toc()` 返回 `[[level, title, page], ...]`
  - `src/finreportparser/extract/pdf_text.py` — 现有 PyMuPDF 使用模式
  - `src/finreportparser/types.py` — 扩展 DocumentResult 字段
  - `src/finreportparser/output/json_writer.py` — 输出格式

  **Acceptance Criteria**:
  - [ ] `extract_toc()` 存在并可运行
  - [ ] 有书签 PDF 返回非空目录；无书签 PDF 返回空列表
  - [ ] 目录被写入输出 JSON/Markdown
  - [ ] 测试通过：有书签、无书签、书签层级 ≥3

  **QA Scenarios**:
  ```
  Scenario: 有书签 PDF 提取目录成功
    Tool: Bash (pytest)
    Preconditions: 创建带书签合成 PDF
    Steps:
      1. pytest tests/unit/test_toc.py::test_extract_toc_with_bookmarks -v
    Expected Result: 返回层级、标题、页码均匹配
    Evidence: .sisyphus/evidence/task-11-toc-extraction.txt
  ```

  **Commit**: YES
  - Message: `feat(extract): add TOC extraction from PyMuPDF bookmarks`
  - Files: `src/finreportparser/extract/toc.py`, `src/finreportparser/types.py`, `src/finreportparser/output/json_writer.py`, `tests/unit/test_toc.py`

- [x] 12. 改进图表检测，降低 false positive

  **What to do**:
  - 修改 `src/finreportparser/pipeline/page_router.py`：
    - 当前仅检查 `"图" in full_text.lower()`，误报率高。
    - 增加组合条件：出现 "图" 且页面包含图片块（`has_images`）且图片块面积占比超过阈值（如 5%）。
    - 或使用更精确的关键词："图 1"、"图1"、"图表"、"figure" 等，而非单独的 "图" 字。
    - 增加排除词：如 "规模图" 在文本中但无图片，则不归类为 CHART_CANDIDATE。
  - 新增测试：仅含文字 "图" 但无图片的页面应归类为 TEXT_RICH；含图片与 "图 1" 的页面应归类为 CHART_CANDIDATE。

  **Must NOT do**:
  - 不得引入 VLM 分类（那是 T14 的工作）
  - 不得改变其他页面类型阈值

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: 启发式规则调整，影响局部
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 3 (T8, T9, T10, T11, T12)
  - **Blocks**: - (T12 可独立)
  - **Blocked By**: T2

  **References**:
  - `src/finreportparser/pipeline/page_router.py:36-37` — 当前图表检测
  - `src/finreportparser/extract/pdf_images.py` — 图片块信息
  - `tests/unit/test_page_router.py` — 现有页面路由测试

  **Acceptance Criteria**:
  - [ ] 含 "图" 但无图片的页面不再被归类为 CHART_CANDIDATE
  - [ ] 含图片与 "图 1" 的页面被归类为 CHART_CANDIDATE
  - [ ] 现有 page_router 测试全部通过
  - [ ] 基准评估中误报页面数下降

  **QA Scenarios**:
  ```
  Scenario: 文字“图”但无图片不触发图表页
    Tool: Bash (pytest)
    Preconditions: 创建含“图”字但无图片的合成 PDF
    Steps:
      1. pytest tests/unit/test_page_router.py::test_text_only_not_chart -v
    Expected Result: classification == TEXT_RICH
    Evidence: .sisyphus/evidence/task-12-chart-detection.txt
  ```

  **Commit**: YES
  - Message: `fix(router): reduce false positives in chart detection`
  - Files: `src/finreportparser/pipeline/page_router.py`, `tests/unit/test_page_router.py`

- [ ] 13. 集成表格语义模型/后端（增强结构理解）

  **What to do**:
  - 在现有 PaddleStructure/MinerU 后端基础上，增加对表格单元格的语义标注：
    - 识别表头行、数据行、合计行、脚注行。
    - 标记行/列是否属于“财务三表”（利润表、资产负债表、现金流量表）。
  - 实现位置：可新增 `src/finreportparser/fusion/table_semantics.py`。
  - 输入：PP-Structure/MinerU 输出的 HTML/Markdown 表格。
  - 输出：在 `TableBlock` 中增加 `semantics` 字段（如 `header_rows`, `data_rows`, `total_row`, `statement_type`）。
  - 注意：不要替换现有后端，只在后端输出之上做后处理。
  - 新增测试：使用合成 HTML 表格验证语义标注。

  **Must NOT do**:
  - 不得重新实现表格结构识别（继续复用 PaddleStructure/MinerU）
  - 不得将语义标注作为强依赖（缺少时回退为空）

  **Recommended Agent Profile**:
  - **Category**: `unspecified-high`
  - **Reason**: 需要理解表格结构、财务知识与类型扩展
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 4 (T13, T14, T15, T16)
  - **Blocks**: - (T13 可独立)
  - **Blocked By**: T7

  **References**:
  - `src/finreportparser/fusion/tables_cross_page.py` — 表格后处理入口
  - `src/finreportparser/types.py` — TableBlock/TableCell 结构
  - `src/finreportparser/ocr/structure.py` — HTML 转 Markdown 流程
  - `src/finreportparser/ocr/mineru_backend.py` — MinerU 输出格式

  **Acceptance Criteria**:
  - [ ] `table_semantics.py` 存在并可导入
  - [ ] 能识别至少 3 种财务报表类型（利润表、资产负债表、现金流量表）
  - [ ] 能识别表头行与合计行
  - [ ] 回归测试：所有现有表格相关测试通过

  **QA Scenarios**:
  ```
  Scenario: 利润表 HTML 被标注为 income_statement
    Tool: Bash (pytest)
    Preconditions: 创建合成利润表 HTML
    Steps:
      1. pytest tests/unit/test_table_semantics.py::test_classify_income_statement -v
    Expected Result: statement_type == "income_statement", header_rows >= 1
    Evidence: .sisyphus/evidence/task-13-table-semantics.txt
  ```

  **Commit**: YES
  - Message: `feat(fusion): add table semantic classification (statement type, header/total rows)`
  - Files: `src/finreportparser/fusion/table_semantics.py`, `src/finreportparser/types.py`, `tests/unit/test_table_semantics.py`

- [ ] 14. 通过 VLM 实现图表语义理解（ChartMeta）

  **What to do**:
  - 在 `src/finreportparser/vlm/` 中新增 `chart_understanding.py`：
    - 接收图片（base64）和 VLM 提供器，调用 provider 返回 JSON 描述图表类型、标题、坐标轴标签、数据系列。
  - 在 `src/finreportparser/pipeline/orchestrator.py` 中，当页面被路由为 CHART_CANDIDATE 且 VLM 可用时调用该模块。
  - 输出到 `ChartBlock`（如 `types.py` 中无，则最小化扩展并加迁移测试）。
  - 使用 prompt 约束输出为 JSON schema，便于解析。
  - 所有测试必须 mocked。

  **Must NOT do**:
  - 不得在未检测到 VLM 可用时阻塞流程（应回退到空 ChartMeta）
  - 不得将图表数据重建为复杂数据结构（仅提取元信息）
  - 不得改变 VLM 提供器协议

  **Recommended Agent Profile**:
  - **Category**: `deep`
  - **Reason**: VLM prompt 工程、JSON schema 约束、与 orchestrator 集成
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 4 (T13, T14, T15, T16)
  - **Blocks**: - (T14 可独立)
  - **Blocked By**: T8

  **References**:
  - `src/finreportparser/vlm/llamacpp_http.py` — 现有 VLM HTTP 调用模式
  - `src/finreportparser/vlm/paddle_vl.py` — T8 实现的提供器
  - `src/finreportparser/pipeline/page_router.py` — CHART_CANDIDATE 路由
  - `src/finreportparser/pipeline/orchestrator.py` — 页面处理流程

  **Acceptance Criteria**:
  - [ ] `chart_understanding.py` 存在并可导入
  - [ ] mocked 测试返回非空 chart_type、title、axes、series
  - [ ] VLM 不可用时回退为空 ChartMeta，不抛错
  - [ ] orchestrator 中 CHART_CANDIDATE 页面被处理并输出 ChartBlock

  **QA Scenarios**:
  ```
  Scenario: mocked VLM 返回图表元信息
    Tool: Bash (pytest)
    Preconditions: 实现 chart_understanding.py
    Steps:
      1. pytest tests/unit/test_chart_understanding.py::test_vlm_returns_chart_meta -v
    Expected Result: chart_type == "bar", axes 包含 "年份", series 非空
    Evidence: .sisyphus/evidence/task-14-chart-understanding.txt
  ```

  **Commit**: YES
  - Message: `feat(vlm): chart semantic understanding via VLM provider`
  - Files: `src/finreportparser/vlm/chart_understanding.py`, `src/finreportparser/pipeline/orchestrator.py`, `src/finreportparser/types.py`, `tests/unit/test_chart_understanding.py`

- [ ] 15. 添加端到端真实券商研报集成测试

  **What to do**:
  - 在 `tests/integration/test_broker_pipeline.py` 中实现：
    - 对 T1 准备的每份真实/合成券商研报 PDF 运行完整 pipeline。
    - 断言：至少提取 N 个关键指标、至少 M 个表格、目录非空（如果 PDF 有书签）。
    - 断言运行时间不超时（如 30 秒/页，可配置）。
  - 该测试允许使用 `@pytest.mark.broker` 标记，默认 CI 中可跳过（如果语料过大）。
  - 使用 `batch/cache.py` 验证缓存/恢复行为。

  **Must NOT do**:
  - 不得引入网络依赖
  - 不得要求真实 GPU（如果启用 VLM，用 mock 或标记跳过）

  **Recommended Agent Profile**:
  - **Category**: `unspecified-high`
  - **Reason**: 需要协调完整 pipeline、语料、缓存
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 4 (T13, T14, T15, T16)
  - **Blocks**: - (T15 可独立)
  - **Blocked By**: T1, T2

  **References**:
  - `src/finreportparser/pipeline/orchestrator.py` — 完整 pipeline
  - `src/finreportparser/batch/cache.py` — 缓存
  - `tests/integration/test_benchmark.py` — T2 的评估框架
  - `tests/unit/test_orchestrator.py` — 现有集成测试风格

  **Acceptance Criteria**:
  - [ ] 至少 1 个端到端 broker PDF 集成测试可运行
  - [ ] 断言提取的指标、表格、目录数量大于 0
  - [ ] 断言运行时间 < 30 秒/页（CPU fast 模式）
  - [ ] 缓存恢复测试：中断后重新运行能命中缓存

  **QA Scenarios**:
  ```
  Scenario: 端到端 broker PDF 解析成功
    Tool: Bash (pytest)
    Preconditions: T1 语料就位
    Steps:
      1. pytest tests/integration/test_broker_pipeline.py::test_parse_real_broker_pdf -v
    Expected Result: 指标数 >= 3，表格数 >= 1，exit 0
    Evidence: .sisyphus/evidence/task-15-broker-pipeline.txt
  ```

  **Commit**: YES
  - Message: `test(integration): end-to-end broker pdf pipeline tests`
  - Files: `tests/integration/test_broker_pipeline.py`

- [ ] 16. 修复 smoke 测试硬编码路径

  **What to do**:
  - 修改 `scripts/smoke_real_sample.py`：
    - 当前 `default_dir = "/home/wh/Documents/KnowledgeBase/..."` 为硬编码路径。
    - 改为从环境变量 `FINREPORTPARSER_SAMPLE_DIR` 读取，默认回退到 `tests/fixtures/broker/`。
    - 如果目录为空，打印帮助信息并退出 0（不抛错）。
  - 在 CI 或本地运行 `python scripts/smoke_real_sample.py` 验证。
  - 可选择性地将脚本移动到 `tests/smoke/` 或保持原位置。

  **Must NOT do**:
  - 不得要求用户必须设置特定路径
  - 不得在找不到文件时崩溃

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Reason**: 脚本参数与环境变量处理
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 4 (T13, T14, T15, T16)
  - **Blocks**: - (T16 可独立)
  - **Blocked By**: None

  **References**:
  - `scripts/smoke_real_sample.py` — 当前硬编码路径
  - `tests/fixtures/broker/` — T1 语料目录

  **Acceptance Criteria**:
  - [ ] 脚本使用 `FINREPORTPARSER_SAMPLE_DIR` 环境变量，默认 `tests/fixtures/broker/`
  - [ ] 空目录时打印帮助并退出 0
  - [ ] 在 `tests/fixtures/broker/` 非空时，脚本能运行完整 pipeline 并输出结果
  - [ ] `python scripts/smoke_real_sample.py` 不抛 FileNotFoundError

  **QA Scenarios**:
  ```
  Scenario: smoke 脚本使用默认 fixtures 目录
    Tool: Bash (python)
    Preconditions: T1 语料存在
    Steps:
      1. python scripts/smoke_real_sample.py
    Expected Result: exit 0，输出结果目录路径
    Evidence: .sisyphus/evidence/task-16-smoke-path.txt
  ```

  **Commit**: YES
  - Message: `fix(smoke): remove hardcoded path and use env var with default fixtures dir`
  - Files: `scripts/smoke_real_sample.py`

---

## Final Verification Wave (MANDATORY — 所有实现任务完成后)

> 4 个审查 agent 并行运行，全部 APPROVE 后向用户展示结果并等待显式 okay。未获得 okay 前不得标记完成。

- [ ] F1. **计划合规审计** — `oracle`
  逐条核对“Must Have”是否已实现（读取文件、运行 pytest、curl/CLI 验证）、“Must NOT Have”是否未出现（搜索禁止模式）。检查 `.sisyphus/evidence/` 证据文件存在。输出：`Must Have [N/N] | Must NOT Have [N/N] | Tasks [N/N] | VERDICT: APPROVE/REJECT`

- [ ] F2. **代码质量审查** — `unspecified-high`
  运行 `ruff check .`（如配置）、`mypy src/`（如配置）、`pytest tests/ -x -q`。检查新增 `as any`/`@ts-ignore`、空 catch、`print`/`console.log`、未使用导入、AI slop 命名（data/result/item/temp）。输出：`Build [PASS/FAIL] | Lint [PASS/FAIL] | Tests [N pass/N fail] | VERDICT`

- [ ] F3. **真实 QA 回归** — `unspecified-high`
  从干净状态运行 `pytest tests/ -v`、基准测试 `pytest tests/integration/test_benchmark.py`、CLI smoke `python -m finreportparser.cli doctor`。逐条执行每个 TODO 中的 QA Scenarios，捕获证据到 `.sisyphus/evidence/final-qa/`。输出：`Scenarios [N/N pass] | Benchmark [N/N] | Integration [N/N] | VERDICT`

- [ ] F4. **范围保真检查** — `deep`
  对每个任务读取“做什么”与实际 diff/文件变更，核对 1:1 无遗漏无膨胀；检查跨任务污染（Task N 改动 Task M 文件）；标记未说明变更。输出：`Tasks [N/N compliant] | Contamination [CLEAN/N issues] | Unaccounted [CLEAN/N files] | VERDICT`

---

## Commit Strategy

- Wave 1: `chore(benchmark): add broker pdf fixtures and benchmark harness`
- Wave 2: `fix(fusion): number regex, quality reprocess, cross-page table merge`
- Wave 3: `feat(vlm,memory,glossary): replace stubs, enforce memory matrix, expand terms`
- Wave 4: `feat(tables,charts,tests): semantic tables, chart understanding, integration tests`
- Final: `chore(release): final verification and evidence collection`

---

## Success Criteria

### Verification Commands
```bash
pytest tests/ -x -q                          # Expected: 91 passed or 89 passed + 2 skipped
pytest tests/integration/test_benchmark.py -v # Expected: all benchmark assertions pass
python -m finreportparser.cli doctor          # Expected: exit 0, no critical errors
```

### Final Checklist
- [ ] 所有 Must Have 已实现
- [ ] 所有 Must NOT Have 未出现
- [ ] 所有测试通过
- [ ] 基准评估框架可运行并输出指标
- [ ] F1-F4 全部 APPROVE
- [ ] 用户显式 okay

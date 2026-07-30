"""Table quality scoring — used as accept/reject gate after repair."""

from __future__ import annotations

import re

from finreportparser.fusion.table_repair import header_looks_glued


def _parse_rows(gfm: str) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in gfm.strip().split("\n"):
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if cells and all(re.match(r"^:?-+:?$", c or "-") for c in cells):
            continue
        rows.append(cells)
    return rows


def score_table(gfm: str) -> float:
    if not gfm or not gfm.strip():
        return 0.0

    rows = _parse_rows(gfm)
    if len(rows) < 2:
        return 0.0

    header_row = rows[0]
    data_rows = rows[1:]
    num_cols = len(header_row)
    num_data_rows = len(data_rows)

    if num_data_rows < 1 or num_cols < 2:
        return 0.0

    total_cells = 0
    empty_cells = 0
    total_text_length = 0

    for row in data_rows:
        for cell in row:
            total_cells += 1
            text_len = len(cell)
            total_text_length += text_len
            if text_len == 0:
                empty_cells += 1
            if "请务必阅读正文之后" in cell:
                return 0.0

    if data_rows and data_rows[0]:
        first_cell = data_rows[0][0]
        contamination_keywords = ["HAITONG", "海通证券", "证券研究报告", "金融工程研究"]
        if any(keyword in first_cell for keyword in contamination_keywords):
            return 0.0

    if total_cells == 0:
        return 0.0

    mean_cell_length = total_text_length / total_cells
    if mean_cell_length > 100:
        return 0.0

    empty_ratio = empty_cells / total_cells
    if empty_ratio > 0.7:
        return 0.0

    score = 1.0
    score -= empty_ratio * 0.2
    score -= (mean_cell_length / 100) * 0.2

    # --- Robustness penalties ---
    # Glued header still present after repair → heavy penalty
    if header_looks_glued(header_row):
        score -= 0.45

    # Header vs data width mismatch
    data_widths = [len(r) for r in data_rows]
    if data_widths:
        median_w = sorted(data_widths)[len(data_widths) // 2]
        if abs(median_w - num_cols) >= 2:
            score -= 0.25
        elif abs(median_w - num_cols) == 1:
            score -= 0.1

    # Too many empty header cells (classic OCR glue remnant)
    empty_header = sum(1 for c in header_row if not c)
    if empty_header >= max(2, num_cols // 2):
        score -= 0.3

    # Single header cell longer than 18 chars while many columns → likely glue
    for c in header_row:
        if len(re.sub(r"\s+", "", c)) >= 18 and num_cols >= 4:
            score -= 0.2
            break

    # Known garbage OCR patterns that indicate unrepaired text
    garbage_markers = ("收孟", "波暗", "W撒", "因于IC", "超收盖", "温价率", "讨级")
    blob = "|".join(header_row + [c for r in data_rows[:3] for c in r])
    hits = sum(1 for m in garbage_markers if m in blob)
    if hits:
        score -= 0.12 * hits

    # Chart date-axis residue (22-01 / 22-07 …) without factor metrics
    dateish = sum(1 for c in header_row if re.search(r"\d{2}-\d{2}", c or ""))
    metricish = any(k in blob for k in ("因子", "展示名称", "年化", "夏普", "RankIC", "转债代码"))
    if dateish >= max(2, num_cols // 3) and not metricish:
        score -= 0.5

    # Chart legend only (第一组/第二组) without factor metrics
    if ("第一组" in blob or "第二组" in blob) and not metricish:
        score -= 0.75

    # Contact / disclaimer footers mis-read as tables
    if re.search(r"电话[：:]|传真[：:]|电子邮件|ht-rd@", blob):
        score -= 0.6

    # Cover / analyst card (SFC, SAC, research email, 核心观点)
    if re.search(r"SFC\s*No\.|SAC\s*No\.|@htsc\.com|核心观点|研究员", blob):
        if not metricish and "转债代码" not in blob:
            score -= 0.85

    # Orphan code fragment: only tickers, no labels (split debris)
    code_cells = sum(1 for c in header_row if re.search(r"\d{6}\.(?:SH|SZ)", c or ""))
    if code_cells >= 2 and not any(k in blob for k in ("转债代码", "转债名称", "排名", "因子名称", "展示名称", "年化")):
        # data rows also pure codes/names without structure
        if num_cols <= 4 and num_data_rows <= 3:
            score -= 0.4

    # Prose fragments with 为0.xx / Pearson 误作表头
    if re.search(r"为\d+\.\d+|Pearson|剔除最小", blob) and not metricish:
        score -= 0.45

    # Dual-panel caption only (图表30 / 图表31) without real header
    if re.search(r"图表\s*\d+", blob) and not metricish and num_data_rows <= 4:
        score -= 0.35

    # Still-glued metric pairs after repair
    if any(re.search(r"(年化波动率\s*最大回撤|卡玛比率\s*因子IC|RankIC\s*超额)", c or "") for c in header_row):
        score -= 0.25

    return max(0.0, min(1.0, score))


def is_acceptable_table(gfm: str) -> bool:
    """Accept tables that clear a modest quality bar after repair."""
    return score_table(gfm) >= 0.35

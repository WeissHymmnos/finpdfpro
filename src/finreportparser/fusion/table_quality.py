"""Table quality scoring — used as accept/reject gate after repair."""

from __future__ import annotations

import re
from collections.abc import Sequence

from finreportparser.fusion.table_repair import header_looks_glued

# Period / year labels that make strong financial table headers
_PERIOD_HEADER_RE = re.compile(
    r"(?:"
    r"20\d{2}\s*年?"
    r"|FY\s*20\d{2}"
    r"|20\d{2}[A-H]"
    r"|[Qq][1-4]"
    r"|[Hh][12]"
    r"|[一二三四]季"
    r"|上半年|下半年|全年"
    r"|同比|环比|YOY|QoQ"
    r")",
    re.I,
)
# Values that should rarely appear as column *headers* (mis-promoted data row)
_VALUE_HEADER_RE = re.compile(
    r"(?:"
    r"^\s*[+-]?\d+(?:\.\d+)?\s*(?:亿|万|元|%|倍|x)?\s*$"
    r"|\d+(?:\.\d+)?\s*(?:亿元|万元|亿|万)"
    r")",
    re.I,
)
_METRIC_LABEL_RE = re.compile(
    r"(?:营业收入|归母净利润|净利润|营收|ROE|ROA|毛利率|净利率|同比|指标|财务)",
)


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


def _empty_column_count(rows: list[list[str]]) -> int:
    if not rows:
        return 0
    width = max(len(r) for r in rows)
    empty = 0
    for col in range(width):
        if all(col >= len(r) or not (r[col] or "").strip() for r in rows):
            empty += 1
    return empty


def _looks_like_author_card(rows: list[list[str]]) -> bool:
    """Cover / author-info / dual-column contact+prose pseudo-tables.

    Author footers often sit *after* related-research rows (beyond row 8), so
    the full table blob is scanned. CN broker residual forms include bare
    证书编号 / SAC 职业证书编号 / 联系人 without English "SAC No." labels.
    """
    # Full table — do not truncate; residual author blocks live at the bottom
    blob = "|".join(c for r in rows for c in r)
    signals = 0
    # English + CN SAC/SFC labels (incl. 职业/执业 证书编号)
    if re.search(
        r"SFC\s*No\.|SAC\s*No\.|SAC\s*职业证书|SAC\s*执业证书|SAC\s*证书",
        blob,
        re.I,
    ):
        signals += 2
    if re.search(r"证书编号\s*[:：]?|职业证书编号|执业证书编号", blob):
        signals += 2
    # SAC-style registration id: S0790522070003 / S0850511010035
    if re.search(r"\bS\d{10,}\b", blob):
        signals += 2
    if re.search(r"@[\w.-]+\.(?:com|cn)", blob):
        signals += 1
    if "核心观点" in blob or "投资要点" in blob:
        signals += 1
    # Role labels: require word boundary-ish so "分析师数据" alone is weaker
    role_hit = bool(re.search(r"(?:首席)?分析师|研究助理|研究员", blob))
    # Stronger when role is a name line ("陶勤英 分析师") not "分析师数据"
    strong_role = bool(
        re.search(
            r"(?:[\u4e00-\u9fff]{2,4}\s*)?(?:首席)?分析师\s*$|"
            r"（分析师）|\(分析师\)|分析师\s*[:：]|研究助理",
            blob,
            re.M,
        )
    ) or bool(re.search(r"[\u4e00-\u9fff]{2,4}\s+分析师", blob))
    if strong_role:
        signals += 2
    elif role_hit:
        signals += 1
    if "研究员" in blob and re.search(r"SAC|SFC|证书", blob, re.I):
        signals += 1
    # bare 联系人 / 联系信息 (with or without colon) on cover/footer cards
    if re.search(r"联系人|联系信息|作者信息", blob):
        signals += 2
        if re.search(r"联系人\s*[:：]|Email|邮箱|电话|Tel", blob, re.I):
            signals += 1
    if re.search(r"执业证书|登记编号|职业证书", blob):
        signals += 2
    if re.search(
        r"(?i)\bTel\s*[:：]|\bFax\s*[:：]|\bE-?mail\s*[:：]|邮箱\s*[:：]|电话\s*[:：]",
        blob,
    ):
        signals += 1
    if re.search(r"\(?0\d{2,3}\)?[-\s]?\d{7,8}", blob):  # phone
        signals += 1
    # Related-research dual-col cover panels (not data grids)
    if re.search(r"相关报告|相关研究", blob):
        signals += 1
    if re.search(r"风险提示", blob):
        signals += 1

    long_cells = sum(1 for r in rows for c in r if len((c or "").strip()) >= 40)
    nums = numeric_cells_early(rows, limit=24)
    # Long prose cells + any author/contact signal → dual-column cover layout
    if long_cells >= 3 and signals >= 1:
        return True
    if long_cells >= 1 and signals >= 2:
        return True
    # Certificate / SAC id + analyst role is never a data table
    if signals >= 2 and re.search(
        r"证书编号|SAC\s*职业|SAC\s*执业|\bS\d{10,}\b|执业证书|职业证书",
        blob,
        re.I,
    ):
        if re.search(r"分析师|研究助理|联系人|研究员|Email|邮箱|电话|Tel|联系信息", blob, re.I):
            return True
    # 联系信息 / 投资要点 dual cover without numerics
    if re.search(r"联系信息|联系人", blob) and re.search(r"投资要点|相关报告|分析师", blob):
        if nums < 3:
            return True

    width = max((len(r) for r in rows), default=0)
    # 2-col layout: short contact cell | long paragraph cell (common on page 1)
    if width == 2:
        left_long = sum(1 for r in rows if len(r) > 0 and len((r[0] or "").strip()) >= 50)
        right_long = sum(1 for r in rows if len(r) > 1 and len((r[1] or "").strip()) >= 50)
        if (left_long >= 1 or right_long >= 1) and signals >= 1 and long_cells >= 1:
            return True
        if left_long + right_long >= 2 and nums < 2:
            return True
    # 3–6 col dual layouts: contact/author cols mixed with long prose (开源/国泰君安 covers)
    if 3 <= width <= 6 and signals >= 2 and long_cells >= 1:
        if nums < 3:
            return True
    # Dual-col cover: long prose + 风险提示/相关报告 and almost no numeric cells
    if long_cells >= 2 and nums < 2 and re.search(r"风险提示|相关报告|相关研究|投资要点", blob):
        return True

    return signals >= 3


def _looks_like_title_stamp_table(rows: list[list[str]]) -> bool:
    """Cover title / series / date stamps mis-read as narrow tables.

    Patterns:
      |  | 量化投资专题报告 |          (2-col, empty first col)
      |  | 2010年05月26日 |
      | 金融工程深度 | 报告日期：… |  |  (3-col cover header)
      | 全球宏观投资… |  |  |
      | ——学海纵横系列之六 |  |  |
    """
    if not rows:
        return False
    width = max(len(r) for r in rows)
    if width < 2 or width > 4:
        return False
    # Must not look like a numeric data table
    if numeric_cells_early(rows, limit=24) >= 2:
        return False

    # Non-empty cell texts
    cells: list[str] = []
    empty = 0
    total = 0
    for r in rows:
        for i in range(width):
            total += 1
            c = (r[i] if i < len(r) else "") or ""
            c = c.strip()
            if c:
                cells.append(c)
            else:
                empty += 1
    if not cells:
        return False
    empty_ratio = empty / max(1, total)
    blob = " ".join(cells)

    stamp_hits = 0
    if re.search(
        r"专题报告|系列报告|深度报告|研究报告|量化投资|金融工程专题|金融工程深度|学海纵横|学海拾珠",
        blob,
    ):
        stamp_hits += 2
    if re.search(r"报告日期|20\d{2}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日", blob):
        stamp_hits += 2
    if re.search(r"中期|年度|周报|月报|季报", blob) and re.search(r"报告", blob):
        stamp_hits += 1
    if re.search(r"——|系列之[一二三四五六七八九十\d]+", blob):
        stamp_hits += 1
    if re.search(r"证券研究报告|固收研究|金融工程研究\s*$", blob):
        stamp_hits += 1

    # Sparse cover layouts: many empty cells + report-ish wording
    if empty_ratio >= 0.4 and stamp_hits >= 2 and len(cells) <= 8:
        return True
    # Classic empty-first-column 2-col stamp
    if width == 2:
        col0_nonempty = sum(1 for r in rows if len(r) > 0 and (r[0] or "").strip())
        if col0_nonempty == 0 and stamp_hits >= 2 and len(cells) <= 4:
            return True
    # Tiny stamp blocks
    if len(cells) <= 3 and stamp_hits >= 2:
        return True
    if len(cells) <= 5 and stamp_hits >= 3 and empty_ratio >= 0.3:
        return True
    return False


def _is_financial_numeric_cell(cell: str) -> bool:
    """True for values/ratios, not bare calendar dates or report titles with years."""
    c = (cell or "").strip()
    if not c:
        return False
    # Pure date stamps are not table "data"
    if re.fullmatch(r"20\d{2}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日", c):
        return False
    if re.fullmatch(r"报告日期\s*[:：]?\s*20\d{2}.*", c):
        return False
    if re.fullmatch(r"20\d{2}[-/.]\d{1,2}[-/.]\d{1,2}", c):
        return False
    # Financial-ish: percent, decimal, or number with unit / comma
    if re.search(r"\d+(?:\.\d+)?\s*%", c):
        return True
    if re.search(r"[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", c):
        return True
    if re.search(r"[+-]?\d+\.\d+", c):
        return True
    if re.search(r"(亿|万|元|倍|bp|bps)\s*$", c) and re.search(r"\d", c):
        return True
    # Bare integer only if short pure number (row index / year alone still weak)
    if re.fullmatch(r"[+-]?\d{1,4}", c):
        return True
    return False


def numeric_cells_early(data_rows: list[list[str]], limit: int = 12) -> int:
    n = 0
    seen = 0
    for r in data_rows:
        for c in r:
            seen += 1
            if _is_financial_numeric_cell(c or ""):
                n += 1
            if seen >= limit:
                return n
    return n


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

    # Cover author cards / title-date stamps must never pass as data tables
    all_rows = [header_row] + data_rows
    if _looks_like_author_card(all_rows):
        return 0.0
    if _looks_like_title_stamp_table(all_rows):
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
        contamination_keywords = [
            "HAITONG",
            "海通证券",
            "证券研究报告",
            "金融工程研究",
            "免责声明",
            "请务必阅读",
        ]
        if any(keyword in first_cell for keyword in contamination_keywords):
            return 0.0
    # Entire "table" is only broker stamps / HF lines
    flat = " ".join(c for r in ([header_row] + data_rows) for c in r)
    if (
        len(flat) < 120
        and re.search(r"证券研究报告|金融工程研究|固收研究|免责声明", flat)
        and numeric_cells_early(data_rows) < 2
    ):
        return 0.0

    if total_cells == 0:
        return 0.0

    mean_cell_length = total_text_length / total_cells
    if mean_cell_length > 100:
        return 0.0
    # Soft reject: many long prose cells even if mean < 100
    long_cells = sum(1 for r in data_rows for c in r if len(c) >= 35)
    if long_cells >= max(3, num_data_rows) and mean_cell_length > 28:
        return 0.0

    # English academic: full-sentence cells mis-read as multi-column tables
    sentence_cells = sum(
        1
        for r in ([header_row] + data_rows)
        for c in r
        if len(c) >= 28 and (" " in c) and (c.count(" ") >= 4 or re.search(r"[.!?]$", c.strip()))
    )
    if sentence_cells >= max(2, (num_data_rows + 1) // 2) and mean_cell_length > 18:
        return 0.0
    if sentence_cells >= 1 and mean_cell_length > 35 and numeric_cells_early(data_rows) < 3:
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
    elif empty_header >= 1:
        score -= 0.08 * empty_header

    # Fully empty columns (text-layer misalignment)
    empty_cols = _empty_column_count([header_row] + data_rows)
    if empty_cols:
        score -= 0.12 * empty_cols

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

    # Single-label header on a wide grid is a transposed chart series row,
    # not a semantic table (legend label + numeric cells, no column labels).
    if num_cols >= 4 and sum(1 for c in header_row if (c or "").strip()) <= 1:
        score -= 0.4

    # Sparse wide grids are chart series / legend rows, not tables.
    # (Header 2/18 filled + data rows 6/18 filled on a chart-axis extraction.)
    all_cells = [c for row in ([header_row] + data_rows) for c in row]
    if num_cols >= 5 and all_cells:
        density = sum(1 for c in all_cells if (c or "").strip()) / len(all_cells)
        if density < 0.35:
            score -= 0.4

    # Chart axis ticks mis-read as a 2-column table (0.8 | 2500, 0.7 | 2000).
    # No header carries a word/label, so this is not a semantic grid.
    if num_cols == 2 and num_data_rows <= 4:
        header_cells = [c.strip() for c in header_row if c and c.strip()]
        numeric_header = all(re.fullmatch(r"[-+]?\d*\.?\d+%?", c) for c in header_cells) if header_cells else False
        label_header = any(re.search(r"[A-Za-z\u4e00-\u9fff]", c or "") for c in header_row)
        if numeric_header and not label_header:
            score -= 0.45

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

    # Chart caption used as a table header (图39 … / 图40 …) — chart legend, not data
    figure_headers = sum(1 for c in header_row if re.search(r"图\s*\d+", c or ""))
    if figure_headers and not any(k in blob for k in ("展示名称", "因子名称", "转债代码", "年化")):
        score -= 0.35 * min(figure_headers, 2)

    # Math formulas masquerading as tables (PP-Structure hallucinates tables on sparse equations)
    # Penalize if we see calculus/trig/geometry symbols that are rare in financial tables
    blob_full = "|".join(header_row + [c for r in data_rows for c in r])
    math_symbols = sum(1 for c in blob_full if c in "π√∫∑∴∂∇∞∝∠≈≡≤≥⌊⌋⌈⌉∈⊆∪∩⊕⊗→⇒∀∃≠±αβγδελμσθφωΔΣΩ")
    math_keywords = len(re.findall(r"\b(?:cos|sin|tan|log|lim|max|min|exp)\b", blob_full, re.I))
    equals_count = blob_full.count("=")
    if math_symbols >= 3 or math_keywords >= 3 or (math_symbols >= 1 and equals_count >= 1) or equals_count >= 2:
        # If it looks like heavy math, penalize heavily so it falls back to text/OCR where Pix2Text can handle it
        if not re.search(r"收益率|波动率|回撤|胜率|IC|IR|夏普", blob_full):
            score -= 0.6

    # Still-glued metric pairs after repair
    if any(re.search(r"(年化波动率\s*最大回撤|卡玛比率\s*因子IC|RankIC\s*超额)", c or "") for c in header_row):
        score -= 0.25

    # --- Semantic header quality (period labels vs promoted data rows) ---
    period_headers = sum(1 for c in header_row if c and _PERIOD_HEADER_RE.search(c))
    value_headers = sum(1 for c in header_row if c and _VALUE_HEADER_RE.search(c))
    if period_headers >= 1:
        score += min(0.08, 0.04 * period_headers)
    if value_headers >= 1:
        # Data values used as headers → lost real header (e.g. years / 财务指标)
        score -= min(0.35, 0.12 * value_headers)

    # Metric-as-header without any period column while body still has values
    # (classic: first data row promoted to header)
    if (
        value_headers == 0
        and period_headers == 0
        and num_cols >= 3
        and _METRIC_LABEL_RE.search(header_row[0] or "")
        and any(_VALUE_HEADER_RE.search(c or "") for c in header_row[1:])
    ):
        score -= 0.2

    # Mild bonus for denser (but not huge) tables with clean headers
    if num_data_rows >= 2 and empty_ratio < 0.15 and period_headers >= 1:
        score += 0.02

    # Journal running headers / dual-panel debris common in academic PDF text layers
    if re.search(r"Pacific-Basin|Finance Journal|et al\.\s*$|Elsevier|ScienceDirect|IEEE Access", blob, re.I):
        if num_data_rows <= 3 and not metricish:
            score -= 0.45
        if re.search(r"Y\.-C\.|Tsai et al", blob):
            score -= 0.5

    numeric_cells = sum(1 for r in data_rows for c in r if re.search(r"[+-]?\d+(?:\.\d+)?%?", c or ""))
    numeric_ratio = numeric_cells / max(1, total_cells)

    # Dual-panel regression scraps: Intercept|Intercept with Panel r1 / R2 and almost no data
    early_cells = header_row + [x for r in data_rows[:3] for x in r]
    intercept_hits = sum(1 for c in early_cells if "Intercept" in (c or ""))
    _panel_labels = {"A:", "B:", "C:", "D:", "E:", "F:"}
    panel_label_headers = sum(
        1 for c in header_row if re.fullmatch(r"[A-F]:?", (c or "").strip()) or (c or "").strip() in _panel_labels
    )
    if intercept_hits >= 1 and re.search(r"\b(Panel|r1|rn-?1|R2)\b", blob):
        if numeric_ratio < 0.5 or numeric_cells < 8 or num_data_rows <= 5:
            return 0.0  # hard reject dual-panel intercept debris
        score -= 0.25
    if intercept_hits >= 2:
        return 0.0
    if panel_label_headers >= 2 and numeric_ratio < 0.45:
        return 0.0

    # Sparse numeric academic junk (mostly labels/words, few numbers)
    if num_data_rows <= 6 and num_cols <= 5 and numeric_ratio < 0.2 and mean_cell_length > 8:
        # keep pure label×year finance tables (have 亿元 / %)
        if not re.search(r"%|亿元|万元|return|std|mean|t-stat|p-value", blob, re.I):
            score -= 0.35

    # Header is only fragment words like "for" / "in" / "the" / "percentage,"
    _junk_hdr = {
        "for",
        "in",
        "the",
        "and",
        "of",
        "to",
        "a",
        "by",
        "all",
        "percentage,",
        "markets.",
        "table",
    }
    short_junk_header = sum(1 for c in header_row if (c or "").strip().lower() in _junk_hdr)
    if short_junk_header >= 1 and num_cols <= 4:
        score -= 0.3
    if short_junk_header >= 2:
        return 0.0

    # Bonus: English academic metric headers
    eng_metric = 0
    for c in header_row:
        cs = (c or "").strip()
        if re.search(
            r"(?i)^(market|return|mean|std|min|max|n|ticker|etf|capm|excess|factor|alpha|beta|sharpe|vol)$",
            cs,
        ) or re.search(r"(?i)return|volatility|sharpe|t-stat|p-value|std\.?|mean", cs):
            eng_metric += 1
    if eng_metric >= 2 and numeric_ratio >= 0.3:
        score += 0.05

    # Require some numeric substance for wide short tables
    if num_cols >= 4 and num_data_rows <= 3 and numeric_ratio < 0.15:
        score -= 0.3

    return max(0.0, min(1.0, score))


def is_acceptable_table(gfm: str) -> bool:
    """Accept tables that clear a modest quality bar after repair."""
    # Slightly stricter than historical 0.35 to drop dual-panel scraps that still score ~0.4–0.5
    return score_table(gfm) >= 0.42


def table_richness(gfm: str) -> tuple[int, int, int, int]:
    """Return (data_rows, cols, period_headers, non_empty_cells) for tie-breaks."""
    rows = _parse_rows(gfm)
    if len(rows) < 2:
        return (0, 0, 0, 0)
    header = rows[0]
    data = rows[1:]
    periods = sum(1 for c in header if c and _PERIOD_HEADER_RE.search(c))
    nonempty = sum(1 for r in data for c in r if (c or "").strip())
    return (len(data), len(header), periods, nonempty)


def prefer_challenger_table(
    incumbent_gfm: str,
    challenger_gfm: str,
    *,
    margin: float = 0.03,
) -> bool:
    """True when *challenger* should replace *incumbent*.

    Requires a clear score win (margin), or equal score with strictly better
    richness (more period headers / rows / non-empty cells, fewer empty cols).
    """
    s_inc = score_table(incumbent_gfm)
    s_ch = score_table(challenger_gfm)
    r_inc = table_richness(incumbent_gfm)
    r_ch = table_richness(challenger_gfm)
    # Occupancy gate: empty OCR/structure tables must not replace a denser
    # text-layer grid even if they score a hair higher.
    if r_inc[3] >= 8 and r_ch[3] < r_inc[3] * 0.65:
        return False
    if s_ch > s_inc + margin:
        return True
    if s_ch < s_inc - 1e-9:
        return False
    # Near-tie: prefer richer / cleaner table
    empty_inc = _empty_column_count(_parse_rows(incumbent_gfm))
    empty_ch = _empty_column_count(_parse_rows(challenger_gfm))
    # Higher periods, more rows, more content, fewer empty columns
    key_inc = (r_inc[2], r_inc[0], r_inc[3], -empty_inc)
    key_ch = (r_ch[2], r_ch[0], r_ch[3], -empty_ch)
    return key_ch > key_inc


def prefer_challenger_table_set(
    incumbent: Sequence[str],
    challenger: Sequence[str],
    *,
    margin: float = 0.03,
) -> bool:
    """Set-level comparison using best-scoring member of each set."""
    if not challenger:
        return False
    if not incumbent:
        return True
    best_i = max(incumbent, key=score_table)
    best_c = max(challenger, key=score_table)
    return prefer_challenger_table(best_i, best_c, margin=margin)

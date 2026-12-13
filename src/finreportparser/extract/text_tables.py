"""Extract tables from PDF text layer (zero GPU/OCR load).

Uses PyMuPDF word boxes → row clustering → column alignment → GFM.
This is the primary quality path for digital (non-scanned) Chinese research PDFs
and is dramatically faster/lighter than PP-Structure.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import pymupdf as fitz

from finreportparser.types import BBox, TableExtract


@dataclass
class _Word:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


def _cluster_rows(words: list[_Word], y_tol: float = 4.0) -> list[list[_Word]]:
    if not words:
        return []
    ordered = sorted(words, key=lambda w: (w.cy, w.x0))
    rows: list[list[_Word]] = [[ordered[0]]]
    for w in ordered[1:]:
        if abs(w.cy - rows[-1][0].cy) <= y_tol:
            rows[-1].append(w)
        else:
            rows.append([w])
    for row in rows:
        row.sort(key=lambda w: w.x0)
    return rows


def _column_breaks(rows: list[list[_Word]], min_gap: float = 4.0) -> list[float]:
    """Infer vertical column split x-positions from inter-word gaps.

    Uses a lower min_gap and lower hit threshold so dense financial tables
    (many narrow numeric columns) still produce enough splits.
    """
    gaps: list[tuple[float, float]] = []  # (gap_mid, gap_size)
    for row in rows:
        for a, b in zip(row, row[1:], strict=False):
            gap = b.x0 - a.x1
            if gap >= min_gap:
                gaps.append(((a.x1 + b.x0) / 2, gap))
    if not gaps:
        return []
    # Cluster gap midpoints (tighter cluster radius for narrow cols)
    gaps.sort(key=lambda g: g[0])
    clusters: list[list[float]] = [[gaps[0][0]]]
    for mid, _sz in gaps[1:]:
        if abs(mid - clusters[-1][-1]) < 8:
            clusters[-1].append(mid)
        else:
            clusters.append([mid])
    # Keep clusters that appear often enough (at least ~25% of rows)
    min_hits = max(2, len(rows) // 4)
    breaks = []
    for cl in clusters:
        if len(cl) >= min_hits:
            breaks.append(sum(cl) / len(cl))
    return sorted(breaks)


def _assign_cells(row: list[_Word], breaks: list[float]) -> list[str]:
    if not breaks:
        return [" ".join(w.text for w in row)]
    cells: list[list[str]] = [[] for _ in range(len(breaks) + 1)]
    for w in row:
        idx = 0
        while idx < len(breaks) and w.cx > breaks[idx]:
            idx += 1
        cells[idx].append(w.text)
    return [" ".join(c).strip() for c in cells]


def _rows_to_gfm(grid: list[list[str]]) -> str:
    if not grid:
        return ""
    # Normalize column count; a cell must never contain a newline (it would
    # split the row when the GFM is reparsed).
    n = max(len(r) for r in grid)
    if n < 2:
        return ""
    norm = []
    for r in grid:
        rr = [" ".join(str(c).split()) for c in r] + [""] * (n - len(r))
        norm.append(rr[:n])
    lines = ["| " + " | ".join(norm[0]) + " |", "| " + " | ".join(["---"] * n) + " |"]
    for r in norm[1:]:
        lines.append("| " + " | ".join(r) + " |")
    return "\n".join(lines)


# Header / metric tokens that mark a multi-cell row as tabular even without digits
_TABLE_ROW_KEYWORDS = (
    "年",
    "%",
    "率",
    "收益",
    "指标",
    "名称",
    "代码",
    "方法",
    "目标",
    "空间",
    "估值",
    "价格",
    "评级",
    "营收",
    "利润",
    "同比",
    "环比",
    "PE",
    "PB",
    "ROE",
    "ROA",
    "DCF",
    "亿元",
    "万元",
    # English academic finance
    "Return",
    "Std",
    "Mean",
    "Market",
    "Ticker",
    "ETF",
    "CAPM",
    "Excess",
    "Factor",
    "Alpha",
    "Beta",
    "Sharpe",
    "t-stat",
    "p-value",
    "Panel",
    "Intercept",
    "Decile",
    "Volatility",
)


_SECTION_HEADING_RE = re.compile(r"^\d+(?:\.\d+){1,3}(?:\s+|(?=[\u4e00-\u9fff]))")


def _row_looks_tabular(row: list[_Word]) -> bool:
    """True if a word-row should stay inside a table region.

    Header rows often lack digits (e.g. 估值方法 | 目标价 | 上行空间) and must
    not be dropped as prose, otherwise the first data row becomes the header.
    """
    if len(row) < 2:
        return False
    cells = [w.text for w in row]
    row_text = "".join(cells)
    # "2.2 主要会计数据和财务指标" is a section heading, not a table row.
    if len(row_text) <= 80 and _SECTION_HEADING_RE.match(row_text):
        return False
    # Long English prose lines often contain years / R2 / p-values — do not
    # treat a single long sentence as a table row just because it has digits.
    if len(cells) >= 12 and sum(len(c) for c in cells) >= 60:
        digit_tokens = sum(1 for c in cells if any(ch.isdigit() for ch in c))
        if digit_tokens / max(1, len(cells)) < 0.35:
            return False
    # Chinese prose paragraph: digits alone must not make it a table row.
    # (Full-width commas + sentence end are prose punctuation, not cells.)
    if len(row_text) >= 40 and ("。" in row_text or "！" in row_text) and row_text.count("，") >= 2:
        return False
    if any(ch.isdigit() for ch in row_text):
        return True
    if any(k in row_text for k in _TABLE_ROW_KEYWORDS):
        return True
    # Short multi-cell header-like rows (no sentence punctuation)
    if len(cells) >= 3 and all(len(c) <= 16 for c in cells):
        if not any(("。" in c or "；" in c or "：" in c or "，" in c or "." in c) for c in cells):
            return True
    return False


_HEADER_START_WORDS = ("估值指标", "指标", "年度", "季度", "项目", "日期", "代码", "简称", "名称")
_PERIOD_ONLY_RE = re.compile(r"(?:20\d{2}\s*年?|[QH]\d|指标|数值|名称|代码|简称|行业|营收|净利润|毛利率|ROE|PE|PB)")


def _row_looks_like_new_header(row: list[_Word]) -> bool:
    """True when a row starts a new table header inside one clustered region."""
    if len(row) < 2:
        return False
    cells = [w.text.strip() for w in row]
    first = cells[0]
    if first not in _HEADER_START_WORDS and not first.endswith(("指标", "名称", "年度", "季度")):
        return False
    rest = [c for c in cells[1:] if c]
    if not rest:
        return False
    return all(_PERIOD_ONLY_RE.fullmatch(c) for c in rest)


def _is_tableish(grid: list[list[str]]) -> bool:
    if len(grid) < 2:
        return False
    cols = [len(r) for r in grid]
    max_cols = max(cols)
    if max_cols < 2:
        return False
    # Majority of rows should have similar width
    from collections import Counter

    c = Counter(cols)
    mode_c, hits = c.most_common(1)[0]
    # 3+ columns is the common financial layout; dense 2-col metric tables
    # (Metric|Value) are allowed when numeric density is high enough.
    if mode_c < 2 or hits < max(2, len(grid) // 2):
        return False
    if mode_c < 3 and max_cols < 3:
        cells_pre = [cell for r in grid for cell in r if cell]
        num_pre = sum(1 for cell in cells_pre if any(ch.isdigit() for ch in cell))
        if not cells_pre or num_pre / len(cells_pre) < 0.35:
            return False
    # Numeric density helps distinguish tables from prose
    cells = [cell for r in grid for cell in r if cell]
    if not cells:
        return False
    numish = sum(1 for c in cells if any(ch.isdigit() for ch in c))
    if numish / len(cells) < 0.25:
        return False
    # Reject grids whose cells are mostly long English sentences
    long_spacey = sum(1 for c in cells if len(c) >= 28 and c.count(" ") >= 4)
    if long_spacey >= max(2, len(cells) // 3):
        return False
    blob = "".join(cells[:40])
    # Reject pure chart-legend residue
    if ("第一组" in blob or "第二组" in blob) and "因子" not in blob and "年化" not in blob:
        empty = sum(1 for r in grid for c in r if not c)
        total = sum(len(r) for r in grid)
        if total and empty / total > 0.3:
            return False
    # Reject contact footers
    if "电话" in blob and ("传真" in blob or "电子邮件" in blob):
        return False
    # Reject cover / author card tables (SFC/SAC/email + 核心观点)
    if re.search(r"SFC\s*No\.|SAC\s*No\.|@[A-Za-z0-9._%+-]+\.[A-Za-z]{2,}|核心观点", blob):
        return False
    # Dual-column cover: many long sentence cells with analyst titles
    long_cells = sum(1 for c in cells if len(c) >= 35)
    if long_cells >= 3 and ("研究员" in blob or "分析师" in blob):
        return False
    # Reject orphan pure-code fragments without a label row (usually mid-split debris)
    codes = sum(1 for c in cells if re.search(r"\d{6}\.(?:SH|SZ)", c))
    if codes >= 2 and not any("转债" in c or "代码" in c or "名称" in c or "排名" in c for c in cells[:12]):
        # keep if looks like a dense code matrix with names on other rows
        has_cn_name = any(re.search(r"[\u4e00-\u9fff]{2,}转", c) for c in cells)
        if not has_cn_name and len(grid) <= 2:
            return False
    return True


def _region_blob(region: list[list[_Word]]) -> str:
    return "".join(w.text for row in region for w in row)


def _looks_like_code_list_region(region: list[list[_Word]]) -> bool:
    """Bond code panels (123072.SZ …) must stay full-width."""
    blob = _region_blob(region)
    return len(re.findall(r"\d{6}\.(?:SH|SZ)", blob)) >= 4


def _looks_like_dual_chart_region(region: list[list[_Word]]) -> bool:
    """Only dual chart panels should be split horizontally."""
    blob = _region_blob(region)
    if _looks_like_code_list_region(region):
        return False
    # Factor performance tables must not be split mid-header
    if "因子名称" in blob or "展示名称" in blob or "年化收益率" in blob:
        return False
    chartish = 0
    if "第一组" in blob or "第二组" in blob or "多空收益" in blob or "做多收益" in blob:
        chartish += 2
    if blob.count("资料来源") >= 2:
        chartish += 2
    if len(re.findall(r"图表\s*\d+", blob)) >= 2:
        chartish += 2
    # Date axes on both sides (22-01 …)
    if len(re.findall(r"\d{2}-\d{2}", blob)) >= 6:
        chartish += 1
    return chartish >= 2


def _maybe_split_region_x(region: list[list[_Word]], min_gap: float = 40.0) -> list[list[list[_Word]]]:
    """Split dual side-by-side *chart* panels only (not code lists / factor tables)."""
    # Academic dual regression panels (Intercept | Intercept) become garbage if split
    blob = _region_blob(region)
    if "Intercept" in blob and ("Panel" in blob or "r1" in blob or "R2" in blob):
        return [region]
    if not _looks_like_dual_chart_region(region):
        return [region]
    words = [w for row in region for w in row]
    if len(words) < 12:
        return [region]
    xs = sorted(w.cx for w in words)
    span = xs[-1] - xs[0]
    if span < 120:
        return [region]
    best_gap = 0.0
    best_x = None
    for a, b in zip(xs, xs[1:], strict=False):
        gap = b - a
        mid = (a + b) / 2
        center = (xs[0] + xs[-1]) / 2
        if gap > best_gap and abs(mid - center) < span * 0.35:
            best_gap = gap
            best_x = mid
    if best_x is None or best_gap < min_gap or best_gap < span * 0.06:
        return [region]
    left_rows: list[list[_Word]] = []
    right_rows: list[list[_Word]] = []
    for row in region:
        left = [w for w in row if w.cx < best_x]
        right = [w for w in row if w.cx >= best_x]
        if left:
            left_rows.append(left)
        if right:
            right_rows.append(right)

    def _avg_words(rows: list[list[_Word]]) -> float:
        if not rows:
            return 0.0
        return sum(len(r) for r in rows) / len(rows)

    if len(left_rows) < 3 or len(right_rows) < 3 or _avg_words(left_rows) < 2.0 or _avg_words(right_rows) < 2.0:
        return [region]
    return [left_rows, right_rows]


def _pipe_lines_to_gfm(lines: list[str]) -> str:
    """Build GFM from explicit pipe-delimited text lines (common in digital PDFs)."""
    rows: list[list[str]] = []
    for pl in lines:
        cells = [c.strip() for c in pl.strip().strip("|").split("|")]
        cells = [c for c in cells if c != ""]  # drop empty from edge pipes only if all empty later
        # keep structure: re-split without dropping internal empties
        cells = [c.strip() for c in pl.strip().strip("|").split("|")]
        if not cells or all(re.match(r"^:?-+:?$", c or "") for c in cells):
            continue
        rows.append(cells)
    return _rows_to_gfm(rows)


def _extract_pipe_text_tables(page: fitz.Page) -> list[TableExtract]:
    """Fallback when words are sparse but text contains ``a | b | c`` rows."""
    raw = page.get_text("text") or ""
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    extracts: list[TableExtract] = []
    block: list[str] = []
    for ln in lines:
        if "|" in ln and not ln.startswith("http"):
            block.append(ln)
        else:
            if len(block) >= 2:
                gfm = _pipe_lines_to_gfm(block)
                if gfm and _is_tableish(
                    [
                        [c.strip() for c in row.strip().strip("|").split("|")]
                        for row in gfm.splitlines()
                        if row.startswith("|") and "---" not in row
                    ]
                ):
                    extracts.append(TableExtract(gfm=gfm, bbox=None, html=None))
            block = []
    if len(block) >= 2:
        gfm = _pipe_lines_to_gfm(block)
        if gfm:
            # Lightweight accept for clear pipe grids
            data_rows = [
                [c.strip() for c in row.strip().strip("|").split("|")]
                for row in gfm.splitlines()
                if row.startswith("|") and "---" not in row
            ]
            if len(data_rows) >= 2 and max(len(r) for r in data_rows) >= 2:
                extracts.append(TableExtract(gfm=gfm, bbox=None, html=None))
    return extracts


def extract_tables_from_page(
    page: fitz.Page,
    *,
    y_tol: float = 4.0,
    min_gap: float = 8.0,
    min_rows: int = 2,
    table_regions: list | None = None,
) -> list[TableExtract]:
    """Extract table candidates purely from the text layer of *page*."""
    raw = page.get_text("words") or []
    # Drop pure pipe glyphs — they break gap-based column inference
    words = [
        _Word(float(w[0]), float(w[1]), float(w[2]), float(w[3]), str(w[4]))
        for w in raw
        if w[4] and str(w[4]).strip() and str(w[4]).strip() not in ("|", "｜")
    ]
    extracts: list[TableExtract] = []

    if len(words) >= 6:
        rows = _cluster_rows(words, y_tol=y_tol)
        if len(rows) >= min_rows:
            regions: list[list[list[_Word]]] = []
            if table_regions:
                # Constrain search to layout-detected table areas
                def _bbox_overlap(
                    box1: tuple[float, float, float, float], box2: tuple[float, float, float, float]
                ) -> float:
                    """Calculate intersection over area of box1."""
                    try:
                        from finreportparser.finreportparser_core import bbox_overlap

                        return bbox_overlap(box1, box2)
                    except ImportError:
                        pass

                    x0_1, y0_1, x1_1, y1_1 = box1
                    x0_2, y0_2, x1_2, y1_2 = box2
                    inter_x0 = max(x0_1, x0_2)
                    inter_y0 = max(y0_1, y0_2)
                    inter_x1 = min(x1_1, x1_2)
                    inter_y1 = min(y1_1, y1_2)

                    if inter_x0 >= inter_x1 or inter_y0 >= inter_y1:
                        return 0.0

                    inter_area = (inter_x1 - inter_x0) * (inter_y1 - inter_y0)
                    area1 = (x1_1 - x0_1) * (y1_1 - y0_1)
                    if area1 == 0:
                        return 0.0
                    return inter_area / area1

                for region in table_regions:
                    if region.label != "table":
                        continue
                    region_bbox = region.bbox
                    region_rows: list[list[_Word]] = []
                    for row in rows:
                        row_bbox = (
                            min(w.x0 for w in row),
                            min(w.y0 for w in row),
                            max(w.x1 for w in row),
                            max(w.y1 for w in row),
                        )
                        if _bbox_overlap(row_bbox, region_bbox) > 0.5:
                            region_rows.append(row)
                    if len(region_rows) >= min_rows:
                        regions.append(region_rows)
            else:
                # Existing full-page heuristic
                current: list[list[_Word]] = []
                for row in rows:
                    is_table_row = _row_looks_tabular(row)
                    if is_table_row:
                        # A new header row (估值指标|2024|2025) starts a new table.
                        if len(current) >= 2 and _row_looks_like_new_header(row):
                            regions.append(current)
                            current = []
                        current.append(row)
                    else:
                        if len(current) >= min_rows:
                            regions.append(current)
                        current = []
                if len(current) >= min_rows:
                    regions.append(current)

            def _extract_region(region: list[list[_Word]]) -> TableExtract | None:
                breaks = _column_breaks(region, min_gap=min_gap)
                if len(breaks) < 1:
                    return None
                # Keep rows in sync with grid trimming so the emitted bbox covers
                # only rows actually present in the GFM (prose rows above a table
                # must not be swallowed into the table bbox).
                row_meta = list(region)
                grid = [_assign_cells(r, breaks) for r in region]
                while grid and all(not r[-1] for r in grid) and len(grid[0]) > 2:
                    grid = [r[:-1] for r in grid]
                while grid and sum(1 for c in grid[0] if c) <= 2 and len(grid) > 2:
                    grid = grid[1:]
                    row_meta = row_meta[1:]
                while len(grid) >= 3:
                    head = "".join(grid[0])
                    rest = "".join("".join(r) for r in grid[1:4])
                    if ("资料来源" in head or re.search(r"\d{2}-\d{2}", head)) and (
                        "因子名称" in rest or "展示名称" in rest or "年化收益" in rest
                    ):
                        grid = grid[1:]
                        row_meta = row_meta[1:]
                        continue
                    # Generic journal/running-header guard: a long Latin line
                    # with no digits and no financial-table vocabulary is prose,
                    # not a table header. Do not key on a journal name.
                    head_text = head.strip()
                    if (
                        len(head_text) >= 30
                        and re.search(r"[A-Za-z]{4}", head_text)
                        and not re.search(r"\d", head_text)
                        and not re.search(
                            r"(?i)(return|market|mean|std|panel|table|factor|alpha|beta|portfolio)",
                            head_text,
                        )
                    ):
                        grid = grid[1:]
                        row_meta = row_meta[1:]
                        continue
                    break
                if not _is_tableish(grid):
                    return None
                gfm = _rows_to_gfm(grid)
                if not gfm:
                    return None
                x0 = min(w.x0 for r in row_meta for w in r)
                y0 = min(w.y0 for r in row_meta for w in r)
                x1 = max(w.x1 for r in row_meta for w in r)
                y1 = max(w.y1 for r in row_meta for w in r)
                return TableExtract(
                    gfm=gfm,
                    bbox=BBox(x0=x0, y0=y0, x1=x1, y1=y1),
                    html=None,
                )

            for region in regions:
                # Horizontal split for dual-panel layouts. If every split panel
                # fails (two 6-col panels -> no valid table), fall back to the
                # unsplit wide grid instead of losing the page.
                produced: list[TableExtract] = []
                for split_region in _maybe_split_region_x(region):
                    table = _extract_region(split_region)
                    if table is not None:
                        produced.append(table)
                if produced:
                    extracts.extend(produced)
                else:
                    table = _extract_region(region)
                    if table is not None:
                        extracts.append(table)

    # Always try pipe-text fallback (catches digital PDFs with embedded ``|``)
    if not extracts:
        extracts.extend(_extract_pipe_text_tables(page))

    # PyMuPDF lattice/stream tables (academic / image-adjacent digital tables)
    extracts.extend(_extract_pymupdf_find_tables(page))
    return extracts


def _collapse_sparse_formula_grid(grid: list[list[str]]) -> list[list[str]] | None:
    """Collapse mostly-empty columns of a formula-heavy table.

    PyMuPDF's cell finder often splits one visual formula cell into several
    narrow columns; keeping only columns with >=2 non-empty cells recovers the
    human layout (category | algorithm) without inventing content.
    """
    if not grid:
        return None
    width = max(len(r) for r in grid)
    rows = [list(r) + [""] * (width - len(r)) for r in grid]
    counts = [sum(1 for r in rows if r[c].strip()) for c in range(width)]
    keep = [c for c, n in enumerate(counts) if n >= 2]
    if len(keep) < 2:
        return None
    out = [[r[c] for c in keep] for r in rows]
    out = [r for r in out if any(c.strip() for c in r)]
    return out if len(out) >= 2 else None


def _extract_pymupdf_find_tables(page: fitz.Page) -> list[TableExtract]:
    """Use PyMuPDF's table finder when word-gap clustering misses wired tables."""
    extracts: list[TableExtract] = []
    try:
        finder = page.find_tables()
    except Exception:
        return extracts
    if not finder:
        return extracts
    try:
        tables = list(finder.tables)
    except Exception:
        return extracts
    for tab in tables:
        try:
            raw = tab.extract()
        except Exception:
            continue
        if not raw or len(raw) < 2:
            continue
        grid: list[list[str]] = []
        for row in raw:
            if not row:
                continue
            cells = [("" if c is None else " ".join(str(c).split())) for c in row]
            row_text = " ".join(c for c in cells if c)
            # A numbered section heading is prose, not a table row.
            if _SECTION_HEADING_RE.match(row_text) and len(row_text) <= 80:
                continue
            if any(cells):
                grid.append(cells)
        if len(grid) < 2:
            continue
        blob = "".join(" ".join(r) for r in grid)
        formula_table = any(sig in blob for sig in ("∑", "\\sum", "sign(", "\\frac"))
        if formula_table and max(len(r) for r in grid) >= 4:
            collapsed = _collapse_sparse_formula_grid(grid)
            if collapsed:
                grid = collapsed
        if not _is_tableish(grid):
            # still accept dense numeric grids with 2+ cols
            cols = max(len(r) for r in grid)
            if cols < 2:
                continue
            cells = [c for r in grid for c in r if c]
            numish = sum(1 for c in cells if any(ch.isdigit() for ch in c))
            if not cells or numish / len(cells) < 0.3:
                continue
        gfm = _rows_to_gfm(grid)
        if not gfm:
            continue
        bbox = None
        try:
            b = getattr(tab, "bbox", None)
            if b is not None and len(b) == 4:
                bbox = BBox(x0=float(b[0]), y0=float(b[1]), x1=float(b[2]), y1=float(b[3]))
        except Exception:
            bbox = None
        extracts.append(TableExtract(gfm=gfm, bbox=bbox, html=None, formula_table=formula_table))
    return extracts

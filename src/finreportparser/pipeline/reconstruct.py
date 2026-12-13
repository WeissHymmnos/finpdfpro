"""Reading-order reconstruction for page blocks.

Merges text/OCR/table/image placeholders by y/x reading order.
Sorting key: (round(y0/10)*10, x0) for multi-column basic support.

Dual-stream reconciliation: when a TABLE block passes the quality gate,
text blocks whose content overlaps >50% with the table's plain text are
suppressed to avoid duplicating table data in the markdown output.
When all tables are rejected, text blocks remain untouched (fail closed
on tables, not text).
"""

import logging
import re
from collections.abc import Callable
from typing import Literal, cast

from finreportparser.fusion.formula_detect import find_formula_lines
from finreportparser.fusion.formula_map import (
    is_trivial_formula_latex,
    is_usable_latex,
    needs_model_refinement,
    normalize_formula_text,
    sanitize_model_latex,
    to_latex_approx,
    worth_l3_recognition,
)
from finreportparser.ocr.formula_backend import FormulaRecognizer
from finreportparser.types import BBox, BlockType, FormulaMeta, PageBlock, PageResult

logger = logging.getLogger(__name__)

FormulaSource = Literal["l1", "pix2text", "paddle_formula", "unknown"]


def _table_plain_text(gfm: str) -> str:
    """Extract plain text from a GFM table string (strip pipes, separators)."""
    lines = gfm.strip().split("\n")
    cells: list[str] = []
    for line in lines:
        line = line.strip()
        if not line.startswith("|"):
            continue
        parts = [c.strip() for c in line.split("|")[1:-1]]
        if all(re.match(r"^[-:]+$", p) or p == "" for p in parts):
            continue
        cells.extend(parts)
    return " ".join(cells)


def _content_overlap_ratio(text: str, table_text: str) -> float:
    """Return fraction of *text*'s non-whitespace characters found in *table_text*.

    Uses SequenceMatcher to ensure contiguous sequence matches rather than
    falsely matching characters from a set.
    """
    text_chars = re.sub(r"\s+", "", text)
    if not text_chars:
        return 0.0
    table_chars = re.sub(r"\s+", "", table_text)
    if not table_chars:
        return 0.0

    import difflib

    matcher = difflib.SequenceMatcher(None, text_chars, table_chars)
    # Get total matching characters in identical sequences
    matched = sum(match.size for match in matcher.get_matching_blocks())
    return matched / len(text_chars)


def _has_unique_alnum(text: str, table_text: str) -> bool:
    """A table missed a header token (IF1212-IF1209) that only this text has."""
    src = _norm_chars(table_text)
    tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9._%\-]{1,}", text or "")
    return any(_norm_chars(tok) not in src for tok in tokens)


def reconcile_text_with_tables(
    text_blocks: list[PageBlock],
    table_blocks: list[PageBlock],
    *,
    overlap_threshold: float = 0.75,
) -> list[PageBlock]:
    """Suppress text blocks that duplicate accepted table content.

    For each text block, if >*overlap_threshold* of its characters appear
    in any accepted table's plain text, the block is suppressed.

    When *table_blocks* is empty (all tables rejected), all text blocks
    are returned unchanged — fail closed on tables, not text.
    """
    if not table_blocks:
        return list(text_blocks)

    table_texts = [_table_plain_text(tbl.text) for tbl in table_blocks if tbl.type == BlockType.TABLE and tbl.text]

    if not table_texts:
        return list(text_blocks)

    result: list[PageBlock] = []
    for block in text_blocks:
        if block.type != BlockType.TEXT or not block.text:
            result.append(block)
            continue
        # Chart/table axis labels such as delta=0.02 are short data labels,
        # not duplicates of the numeric table body.
        if re.fullmatch(r"\s*[A-Za-z_]+\s*=\s*[\d.%-]+\s*", block.text):
            result.append(block)
            continue
        max_overlap = 0.0
        best_table = ""
        for tt in table_texts:
            ratio = _content_overlap_ratio(block.text, tt)
            if ratio > max_overlap:
                max_overlap = ratio
                best_table = tt
        if max_overlap > overlap_threshold and not (
            _has_unique_numeric(block.text, best_table) or _has_unique_alnum(block.text, best_table)
        ):
            continue
        result.append(block)
    return result


_NUMERIC_CELL_RE = re.compile(r"^[-+(]?\d[\d,.]*%?[)]?$")
_ROW_LABELS = frozenset(
    {
        "年化收益",
        "年化收益率",
        "最大回撤",
        "夏普比率",
        "卡玛比率",
        "超额收益",
        "信息比率",
        "胜率",
        "月度胜率",
        "日度胜率",
        "波动率",
        "区间汇总",
        "样本协方差",
        "因子模型",
        "压缩估计",
        "估计量组合",
    }
)


def _parse_table_rows(text: str) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if cells and all(re.fullmatch(r":?-+:?", c or "") for c in cells):
            continue
        rows.append(cells)
    return rows


def _rows_to_table_gfm(rows: list[list[str]]) -> str:
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    norm = [list(r) + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(norm[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
    for row in norm[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _header_is_data_row(row: list[str]) -> bool:
    """True when a fragment's first row is really a metric data row."""
    if not row:
        return False
    label = row[0].strip()
    values = [c.strip() for c in row[1:] if c.strip()]
    if label not in _ROW_LABELS or not values:
        return False
    numeric = sum(1 for value in values if _NUMERIC_CELL_RE.match(value))
    return numeric >= max(1, len(values) * 0.8)


def stitch_adjacent_table_fragments(tables: list[PageBlock]) -> list[PageBlock]:
    """Merge vertically adjacent table fragments of one physical table.

    Text-layer extraction often splits a factor table into one fragment per
    row (``区间汇总`` + ``最大回撤`` …), 1–3 pt apart with identical x/width.
    Stitching keeps every row under one header instead of exporting 20 tiny
    tables (and hitting the per-page table cap).
    """
    if len(tables) < 2:
        return list(tables)
    ordered = sorted(tables, key=lambda b: b.bbox.y0 if b.bbox else 0.0)
    merged: list[PageBlock] = []
    for block in ordered:
        if not merged or block.bbox is None or merged[-1].bbox is None:
            merged.append(block)
            continue
        prev = merged[-1]
        pb, bb = prev.bbox, block.bbox
        assert pb is not None and bb is not None
        aligned = abs(pb.x0 - bb.x0) <= 5.0 and abs(pb.x1 - bb.x1) <= 5.0
        gap = bb.y0 - pb.y1
        base_rows = _parse_table_rows(prev.text or "")
        next_rows = _parse_table_rows(block.text or "")
        if not aligned or not (0.0 <= gap <= 3.0) or not base_rows or not next_rows:
            merged.append(block)
            continue
        width = max(len(r) for r in base_rows)
        next_width = max(len(r) for r in next_rows)
        base_nums = len(re.findall(r"\d", "".join("".join(r) for r in base_rows)))
        next_nums = len(re.findall(r"\d", "".join("".join(r) for r in next_rows)))
        if base_nums == 0 and next_nums > 0:
            # Header-only fragment: keep it as its own table rather than
            # merging it into the numeric body with a width-mismatched header.
            merged.append(block)
            continue
        if abs(width - next_width) > 1:
            merged.append(block)
            continue
        width = max(width, next_width)
        header = list(base_rows[0])
        next_header = list(next_rows[0])
        # A collapsed header can be one cell short (e.g. the first period value
        # was merged with the row label). Insert the missing cell after the label.
        if len(header) < width:
            header = [header[0]] + [""] * (width - len(header)) + header[1:]
        base_data = [list(r) + [""] * (width - len(r)) for r in base_rows[1:]]
        next_data = [list(r) + [""] * (width - len(r)) for r in next_rows]
        if [re.sub(r"\s+", "", c) for c in next_header] == [re.sub(r"\s+", "", c) for c in header]:
            extra_rows = next_data[1:]
        elif _header_is_data_row(next_header):
            extra_rows = next_data
        else:
            merged.append(block)
            continue
        if not extra_rows:
            merged.append(block)
            continue
        combined = [header] + base_data + extra_rows
        metadata = dict(prev.metadata or {})
        metadata["stitched_fragments"] = int(metadata.get("stitched_fragments", 1)) + 1
        prev.text = _rows_to_table_gfm(combined)
        prev.bbox = BBox(
            x0=min(pb.x0, bb.x0),
            y0=min(pb.y0, bb.y0),
            x1=max(pb.x1, bb.x1),
            y1=max(pb.y1, bb.y1),
        )
        prev.metadata = metadata
    return merged


def salvage_dropped_table_headers(dropped: list[PageBlock], kept: list[PageBlock]) -> list[PageBlock]:
    """Keep header cells from a discarded duplicate table.

    When a header-bearing candidate loses dedupe to a headerless body, the
    body's numeric values are kept but the header tokens (IF1212-IF1209,
    因子基础算法) disappear. Preserve just that first row as text.
    """
    kept_blob = re.sub(r"\s+", "", "\n".join(b.text or "" for b in kept))
    out: list[PageBlock] = []
    for block in dropped:
        if any(block is other for other in kept):
            continue
        lines = [line.strip() for line in (block.text or "").splitlines() if line.strip().startswith("|")]
        if len(lines) < 2:
            continue
        cells = [c.strip() for c in lines[0].strip("|").split("|")]
        cells = [c for c in cells if c and not re.fullmatch(r":?-+:?", c)]
        if not cells:
            continue
        unique = [c for c in cells if re.sub(r"\s+", "", c) not in kept_blob]
        if not unique:
            continue
        out.append(
            PageBlock(
                type=BlockType.TEXT,
                bbox=block.bbox,
                text=" | ".join(cells),
                metadata={"salvaged_table_header": True},
            )
        )
    return out


def dedupe_contained_tables(tables: list[PageBlock]) -> list[PageBlock]:
    """Drop duplicate table extractions of the same page region.

    PyMuPDF ``find_tables`` and word-gap clustering often return the same grid
    twice (tight + expanded bbox) with different header layouts, plus headerless
    continuation fragments. Characters overlap may be low when row/column
    alignment differs, so spatial IoU is the primary duplicate signal.
    """
    if len(tables) < 2:
        return list(tables)
    indexed = list(enumerate(tables))

    def _area(block: PageBlock) -> float:
        bb = block.bbox
        if bb is None:
            return 0.0
        return max(0.0, bb.x1 - bb.x0) * max(0.0, bb.y1 - bb.y0)

    def _cells(block: PageBlock) -> int:
        count = 0
        for line in (block.text or "").splitlines():
            line = line.strip()
            if not line.startswith("|"):
                continue
            for cell in line.strip("|").split("|"):
                if cell.strip() and not re.fullmatch(r":?-+:?", cell.strip()):
                    count += 1
        return count

    def _grid_stats(block: PageBlock) -> tuple[int, int, int, int]:
        """(filled cells, total cells, rows, columns) for a GFM table."""
        grid = [
            [c for c in line.strip().strip("|").split("|") if not re.fullmatch(r"\s*:?-+:?\s*", c)]
            for line in (block.text or "").splitlines()
            if line.strip().startswith("|")
        ]
        grid = [row for row in grid if row]
        if not grid:
            return (0, 0, 0, 0)
        total = sum(len(row) for row in grid)
        filled = sum(1 for row in grid for cell in row if cell.strip())
        cols = max(len(row) for row in grid)
        return (filled, total, len(grid), cols)

    def _quality(block: PageBlock) -> tuple[int, int, int, float, int, int, float]:
        """Rank overlapping candidates: no data loss first, then tidiness.

        Two extractors often describe the same region. Keep the candidate that
        carries the most numeric tokens (so a value is never dropped), and among
        equally complete ones prefer the denser grid — fewer empty padding
        columns, no ragged rows.
        """
        filled, total, rows, _cols = _grid_stats(block)
        density = (filled / total) if total else 0.0
        # Footnote rows merged into the body can inflate the raw numeric count;
        # they are not data values, so ignore them when measuring completeness.
        data_text = "\n".join(
            line for line in (block.text or "").splitlines() if not re.match(r"^\|\s*注\s*\d*\s*[：:]", line)
        )
        numbers = len(re.findall(r"[+-]?\d[\d,]*\.?\d*%?", data_text))
        # Header/caption tokens (IF1212-IF1209, 调整前) are content too: when
        # two extractions have the same numeric values, keep the one that
        # also preserves the header instead of the denser headerless body.
        tokens = len(set(re.findall(r"[A-Za-z0-9]{2,}", data_text)))
        first_row = next((line for line in (block.text or "").splitlines() if line.strip().startswith("|")), "")
        header_tokens = len(set(re.findall(r"[A-Za-z0-9]{2,}", first_row)))
        return (numbers, header_tokens, tokens, round(filled * density, 2), filled, rows, _area(block))

    def _contained(inner: PageBlock, outer: PageBlock) -> bool:
        ib, ob = inner.bbox, outer.bbox
        if ib is None or ob is None:
            return True  # no geometry: fall back to text containment
        inter_w = max(0.0, min(ib.x1, ob.x1) - max(ib.x0, ob.x0))
        inter_h = max(0.0, min(ib.y1, ob.y1) - max(ib.y0, ob.y0))
        area = _area(inner)
        return area > 0 and (inter_w * inter_h) / area >= 0.75

    def _iou(a: PageBlock, b: PageBlock) -> float:
        ab, bb = a.bbox, b.bbox
        if ab is None or bb is None:
            return 0.0
        inter_w = max(0.0, min(ab.x1, bb.x1) - max(ab.x0, bb.x0))
        inter_h = max(0.0, min(ab.y1, bb.y1) - max(ab.y0, bb.y0))
        inter = inter_w * inter_h
        union = _area(a) + _area(b) - inter
        return inter / union if union > 0 else 0.0

    def _text_subset(inner: PageBlock, outer: PageBlock) -> bool:
        inner_t = _table_plain_text(inner.text or "")
        outer_t = _table_plain_text(outer.text or "")
        if not inner_t or not outer_t:
            return False
        if len(inner_t) >= 12 and inner_t in outer_t:
            return True
        return _content_overlap_ratio(inner.text or "", outer.text or "") >= 0.75

    def _numbers(block: PageBlock) -> set[str]:
        return set(re.findall(r"[+-]?\d[\d,]*(?:\.\d+)?%?", block.text or ""))

    def _numeric_subset(inner: PageBlock, outer: PageBlock) -> bool:
        a, b = _numbers(inner), _numbers(outer)
        return bool(a) and a <= b

    def _duplicate(a: PageBlock, b: PageBlock) -> bool:
        if a.bbox is not None and b.bbox is not None:
            if _iou(a, b) >= 0.5:
                return True
            return _contained(a, b) and (_text_subset(a, b) or _numeric_subset(a, b))
        return _text_subset(a, b)

    # Keep the richest extraction first; it wins its overlap group.
    kept: list[tuple[int, PageBlock]] = []
    for i, block in sorted(indexed, key=lambda pair: _quality(pair[1]), reverse=True):
        if any(_duplicate(block, other) for _j, other in kept):
            continue
        kept.append((i, block))
    kept.sort(key=lambda pair: pair[0])
    return [block for _i, block in kept]


def is_fake_formula(latex: str) -> bool:
    """Detect if a formula extracted by a vision model is actually just plain text (e.g. Figure captions).

    Prefer drop-over-keep for OCR garble so balanced markdown stays human-clean
    without extra model cost (tighter gates, not more OCR).
    """
    if not latex:
        return True

    stripped = latex.strip()
    # Empty / placeholder shells emitted when OCR fails
    if stripped in ("$$", "$$$$", "$", "$$ $$"):
        return True
    if re.search(r"Failed to extract formula|Formula placeholder", stripped, re.I):
        return True
    # Strip display wrappers for content checks
    core = re.sub(r"^\$+|\$+$", "", stripped).strip()
    if not core or re.fullmatch(r"\\text\{[^}]*\}", core):
        return True

    text_version = latex.replace(" ", "")
    # Pix2Text often wraps captions in \mathrm
    if "mathrm{Fig" in text_version or "text{Fig" in text_version:
        return True
    if "mathrm{Table" in text_version or "text{Table" in text_version:
        return True
    if "mathrm{Note" in text_version or "text{Note" in text_version:
        return True
    # Model preamble / macro dump (not a real equation)
    if re.search(r"\\newcommand|\\DeclareMathOperator|\\usepackage|\\documentclass", latex):
        return True
    # Chart-axis / drawing residue mis-OCR'd as formula (picture env, dashed rules)
    if re.search(r"\\begin\{picture\}|\\end\{picture\}|\\put\b|\\line\b|\\vector\b", latex):
        return True
    if re.search(r"-{8,}", latex):  # long dashed chart lines from axis OCR
        return True
    # Long dotted axis / leader residue (........ or \cdot spam)
    if re.search(r"(?:\.\s*){8,}", latex) or re.search(r"(?:\\cdot\s*){5,}", latex):
        return True
    # Contact / email / phone OCR into latex (cover cards mis-cropped as formula)
    if re.search(r"@[\w.-]+\.(?:com|cn|net|org)\b", latex, re.I):
        return True
    if re.search(
        r"(?:电话|邮箱|证书编号|登记编号|联系人|执业证书|SAC\s*No|SFC\s*No|"
        r"\bE-?mail\s*[:：]|\bTel\s*[:：]|\bFax\s*[:：])",
        latex,
        re.I,
    ):
        return True
    # CN landline OCR as math: "0 2 1 - 6 3 3 2 5 8 8 8" / "021-63325888"
    compact_digits = re.sub(r"\s+", "", latex)
    if re.search(r"0?21[-–]?\d{7,8}", compact_digits) or re.search(r"0?10[-–]?\d{7,8}", compact_digits):
        return True
    if re.search(r"(?:0\s*2\s*1|0\s*1\s*0).{0,8}(?:\d[\s\-–]*){6,}", latex):
        return True
    # Spaced OCR letter salad: "F e g s s s", "A n s i t i o n"
    if re.search(r"(?:[A-Za-z]\s+){3,}[A-Za-z]", latex):
        return True
    # Spaced-digit salad without heavy math (phone / date / axis ticks)
    # e.g. "0 2 1 - 6 3 3 2 5 8 8 8" or "2 0 1 7-0 3-1 7" or date-as-\frac
    isolated_digits = len(re.findall(r"(?<![\d.])\d(?![\d.])", latex))
    has_heavy_math = bool(
        re.search(
            r"\\sum\b|\\int\b|\\prod\b|\\sigma\b|\\alpha\b|\\beta\b|\\rho\b|"
            r"\\gamma\b|\\varepsilon\b|\\phi\b|\\Phi\b|\\partial\b|"
            r"\\mathbb\b|\\leq\b|\\geq\b|ES\b|VaR\b|w_\{",
            latex,
        )
    )
    if isolated_digits >= 8 and not has_heavy_math:
        return True
    if re.search(r"(?:\d[\s\-–]+){5,}\d", latex) and not has_heavy_math:
        if len(re.findall(r"\d", latex)) >= 8:
            return True
    # Garbled axis labels: "0 0^9_6", spaced digits with no real operators
    if re.search(r"\d\s+\d\^\d|0\s*0\^\d|\\mathrm\{\s*~\s*\d", latex) and not re.search(
        r"\\frac\b|\\sum\b|\\int\b|\\sigma\b|w_\{|ES|VaR", latex
    ):
        return True
    # \intertext: always junk when body is empty, filler, or non-math prose
    # (real display math almost never needs OCR-emitted intertext dumps)
    if re.search(r"\\intertext", latex):
        bodies = re.findall(r"\\intertext\{([^}]*)\}", latex)
        if not bodies or any(not (b or "").strip() for b in bodies):
            return True
        for body in bodies:
            b = body.strip()
            # Letters/spaces only, or spaced garble, or no math tokens
            if re.fullmatch(r"[A-Za-z\s\.\,\;\:\-]+", b) and len(b) >= 2:
                return True
            if re.search(r"(?:[A-Za-z]\s+){2,}[A-Za-z]", b):
                return True
        # intertext present without heavy math operators → section/OCR noise
        if not re.search(r"\\frac\b|\\sum\b|\\int\b|\\sigma\b|\\alpha\b|\\beta\b|\\rho\b|\\mathbb\b", latex):
            return True
    if re.search(r"\\textit\{\s*\}", latex) and not re.search(r"[=<>≈≠]|\\frac\b|\\sum\b|\\int\b|\\sigma\b", latex):
        return True
    # Pure decorative symbol arrays (legend markers, chart stars/daggers)
    if re.search(r"\\begin\{(?:array|matrix|pmatrix|bmatrix)", latex):
        # Use (?![a-zA-Z]) not \b: \ddag_3 has '_' which is a word char.
        decors = len(
            re.findall(
                r"\\(?:ddag|dagger|star|bullet|circ|ast|sharp|flat)(?![a-zA-Z])",
                latex,
            )
        )
        real_math = len(
            re.findall(
                r"\\(?:frac|sum|int|prod|sqrt|partial|alpha|beta|sigma|lambda|theta|mu|rho|leq|geq|times)(?![a-zA-Z])|=",
                latex,
            )
        )
        if decors >= 2 and real_math == 0:
            return True
        # Empty-cell matrices with only tiny integers (axis tick / index residue)
        emptied = re.sub(r"\\(?:begin|end)\{[^}]+\}", "", latex)
        emptied = re.sub(r"\\[a-zA-Z]+\*?", "", emptied)
        emptied = re.sub(r"[\{\}\[\]\(\)&\\\\\s,;:]", "", emptied)
        if emptied and re.fullmatch(r"\d{1,6}", emptied) and not re.search(r"[=+\-*/]|\\frac|\\sum|\\leq|\\geq", latex):
            return True
        # texttt/mathtt array spam without equations (UI / email OCR)
        if re.search(r"\\texttt\{|\\mathtt\{", latex) and not re.search(r"[=<>≈≠]|\\frac\b|\\sum\b|\\int\b", latex):
            return True
    # A wide formula-heavy table fragment is not one equation: many sums and
    # no equality means text/table rows were glued together.
    if len(latex) > 350 and latex.count("\\sum") >= 6 and not re.search(r"[=<>≈≠]", latex):
        return True

    # Only digit / punctuation debris with no operators
    if re.fullmatch(r"[\d\s\.\,\;\:\-]+", core) and len(core) < 40:
        return True
    # Citation residue: "[27–31]."
    if re.fullmatch(r"\[\s*\d+[\s–\-—,–]+\d+\s*\]\.?", core):
        return True
    # Chinese prose mis-promoted as formula (drop-over-keep)
    if re.search(r"[\u4e00-\u9fff]{4,}", latex) and re.search(r"[。；]|我们|策略|权重|因子|综合|令|构建", latex):
        if not re.search(r"\\frac\b|\\sum\b|\\int\b|\\sigma\b|ES\b|VaR\b", latex):
            return True
    # Dashed chart / rule arrays (----- lines)
    if re.search(r"(?:-{5,}\s*){2,}|\\begin\{array\}[^}]*\}(?:\s*\{?-+\s*\\\\){2,}", latex):
        return True
    if re.search(r"\\begin\{array\}[^}]*\}(?:[^\\]|\\(?!end))*?-{5,}", latex) and not re.search(
        r"\\frac\b|\\sum\b|=", latex
    ):
        return True
    # Repeated +x/+y spam from chart OCR
    if re.search(r"(?:\+\\?dot\{[xy]\}|\+[xy]){5,}", latex):
        return True
    if latex.count("+y") >= 6 or latex.count("+x") >= 6:
        return True
    # Dense \neq / \vert garble without real operators
    if latex.count("\\neq") >= 4 and not re.search(r"\\frac\b|\\sum\b|\\int\b", latex):
        return True
    # Date-like spaced digits (even if wrapped in mathbb/sharp)
    if re.search(r"2\s*0\s*2\s*\d", latex) and isolated_digits >= 6:
        if not re.search(r"\\frac\b|\\sum\b|\\int\b|\\sigma\b|ES\b|VaR\b", latex):
            return True
    # Degenerate frac shells
    if re.search(r"\\frac\{\s*\d+\s*\}\s*\{\s*\\approx\s*\}", latex):
        return True
    # CJK garble crumbs with ∞ / mismatched braces
    if re.search(r"[\u4e00-\u9fff]", latex) and re.search(r"[∞%]|\\infty", latex):
        if not re.search(r"\\frac\b|\\sum\b|\\sigma\b", latex):
            return True
    # Spaced \dot{x} chains without equals
    if re.search(r"(?:\\dot\{[xy]\}.*){4,}", latex) and not re.search(r"[=]", latex):
        if not re.search(r"\\frac\b|\\sum\b", latex):
            return True

    # If there is absolutely no LaTeX structure (no braces, no backslashes)
    # and no equals/inequality sign, it's just plain text (e.g., a table row)
    if not re.search(r"[\[\]\{\}\\]", latex) and not re.search(r"[=<>≈≠]", latex):
        return True

    # Short Greek-only fragments (\beta_{ik}\lambda_{k}) are operands split
    # by the PDF, not model hallucinations; keep them so the merge can run.
    if len(latex) <= 40 and re.search(
        r"\\(?:alpha|beta|gamma|delta|epsilon|varepsilon|lambda|mu|rho|sigma|theta|phi|Phi|partial)\b", latex
    ):
        return False

    # Remove all latex commands and braces
    clean = re.sub(r"\\[a-zA-Z]+", "", latex)
    clean = re.sub(r"[\{\}\~\\\^_]", "", clean)
    clean = clean.replace(" ", "").replace("&", "").strip()

    # Count alphabet characters
    alphas = sum(1 for c in clean if c.isalpha())
    if len(clean) > 0 and (alphas / len(clean)) > 0.85:
        # Mostly alphabetical, no math operators?
        if not re.search(r"[=<>≈≠\+\-\*/\^]", latex) and len(latex) > 20:
            return True

    return False


def is_likely_formula(text: str) -> bool:
    """Heuristic to detect if a text string is highly mathematical.

    Kept strict so balanced/Pix2Text does not OCR-crop every dense number line
    (major wall-time source on research PDFs).
    """
    if not text:
        return False
    from finreportparser.fusion.math_unicode import normalize_math_alphanumerics

    t = normalize_math_alphanumerics(text).strip()
    if len(t) > 160 or len(t) < 4:
        return False
    # Skip pure percentage / axis-tick lines
    if re.fullmatch(r"[\d\s\.\,\-%‰]+", t):
        return False
    if t.count("%") >= 2 and not re.search(r"[=≈≠]", t):
        return False

    math_symbols = set("=+-*/<>~^_|∑∏∫∂∆∇∈∉⊂⊃∪∩×÷±∞≈≠≤≥()[]{}")
    greek = sum(1 for c in t if "\u0370" <= c <= "\u03ff")
    math_chars = sum(1 for c in t if c in math_symbols or c.isdigit()) + greek * 2
    ratio = math_chars / len(t)
    has_eq = bool(re.search(r"[=≈≠≤≥]", t))
    has_greek_or_sub = greek > 0 or bool(re.search(r"[_^]|\\frac|\\sum|w_i|\\sigma|\\alpha|\\beta", t))

    if ratio > 0.40 and has_eq:
        return True
    if has_eq and has_greek_or_sub and ratio > 0.25 and len(t) <= 80:
        return True
    return False


_HEADING_RE = re.compile(
    r"^\s*(?:\d+(?:\.\d+){1,3}[\s、．.]|第[一二三四五六七八九十百]+[章节]|[一二三四五六七八九十]+[、.])"
)


def _looks_like_heading(text: str) -> bool:
    """Section headings are content even when they overlap a table bbox."""
    return bool(text and len(text.strip()) <= 80 and _HEADING_RE.match(text))


_SALVAGE_JUNK = ("table_", "ole_link", "docstart", "http://", "https://")


def salvage_rejected_table_text(gfm: str, existing_text: str, *, max_rows: int = 12) -> str | None:
    """Preserve alphanumeric content from a rejected pseudo-table.

    A low-quality table can still contain real chart-axis labels or unique
    values (e.g. 2008-04, 2015-8). Dropping the grid is correct, but silently
    dropping those tokens is not. Keep only rows that carry a numeric/Latin
    token absent from the rest of the page; no filename/brand rules.
    """
    lines = [line.strip() for line in (gfm or "").splitlines() if line.strip().startswith("|")]
    if len(lines) < 2:
        return None
    current = re.sub(r"\s+", "", existing_text or "")
    kept: list[str] = []
    for line in lines[1:]:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not cells or all(re.fullmatch(r":?-+:?", cell or "") for cell in cells):
            continue
        unique: list[str] = []
        for cell in cells:
            if not cell or not re.search(r"[A-Za-z0-9\u4e00-\u9fff]", cell):
                continue
            low = cell.lower()
            if any(junk in low for junk in _SALVAGE_JUNK):
                continue
            compact = re.sub(r"\s+", "", cell)
            if compact and compact not in current:
                unique.append(cell)
        if unique:
            kept.append(" ".join(unique))
        if len(kept) >= max_rows:
            break
    return "\n".join(kept) if kept else None


def _is_row_inside_table(text: str, table_text: str) -> bool:
    """True when every cell of *text* already appears in the table cells."""
    cells = [re.sub(r"\s+", "", cell) for cell in re.split(r"[|\n\t]", text or "")]
    cells = [cell for cell in cells if len(cell) >= 2]
    if len(cells) < 2:
        return False
    table_cells = {re.sub(r"\s+", "", cell) for cell in re.split(r"[|\n]", table_text or "")}
    table_cells = {cell for cell in table_cells if cell}
    return all(any(cell in existing for existing in table_cells) for cell in cells)


def _has_unique_numeric(text: str, table_text: str) -> bool:
    """True when *text* carries a number the table block does not contain."""
    table_norm = _norm_chars(table_text)
    for token in re.findall(r"\d[\d,.]*%?", text or ""):
        if _norm_chars(token) not in table_norm:
            return True
    return False


def reconcile_text_with_bboxes(
    text_blocks: list[PageBlock],
    target_blocks: list[PageBlock],
    *,
    overlap_threshold: float = 0.4,
) -> list[PageBlock]:
    """Suppress text blocks that overlap heavily with target blocks (e.g. formulas/tables) by bbox."""
    if not target_blocks:
        return list(text_blocks)

    result: list[PageBlock] = []
    for block in text_blocks:
        if not block.bbox:
            result.append(block)
            continue
        # A numbered section heading can fall inside an over-wide table bbox;
        # never drop it as table-overlap text.
        if _looks_like_heading(block.text or ""):
            result.append(block)
            continue

        overlap = False
        o_bbox = block.bbox
        o_area = (o_bbox.x1 - o_bbox.x0) * (o_bbox.y1 - o_bbox.y0)

        if o_area > 0:
            for tgt in target_blocks:
                if not tgt.bbox:
                    continue
                # Bbox overlap alone must not delete text that the table did not
                # actually capture (e.g. a row the table extractor missed).
                if (
                    tgt.type == BlockType.FORMULA
                    and re.search(r"[\u4e00-\u9fff]", block.text or "")
                    and not re.search(r"[\u4e00-\u9fff]", tgt.text or "")
                ):
                    # A wide formula bbox must not delete CJK prose/header text.
                    continue
                if tgt.type == BlockType.TABLE:
                    # A row the table already contains verbatim is a duplicate,
                    # even when column splitting makes the overlap ratio low.
                    if _is_row_inside_table(block.text or "", tgt.text or ""):
                        pass
                    else:
                        ratio = _content_overlap_ratio(block.text or "", tgt.text or "")
                        if ratio < 0.6 or _has_unique_numeric(block.text or "", tgt.text or ""):
                            continue
                t_bbox = tgt.bbox
                ix0 = max(o_bbox.x0, t_bbox.x0)
                iy0 = max(o_bbox.y0, t_bbox.y0)
                ix1 = min(o_bbox.x1, t_bbox.x1)
                iy1 = min(o_bbox.y1, t_bbox.y1)
                if ix1 > ix0 and iy1 > iy0:
                    inter_area = (ix1 - ix0) * (iy1 - iy0)
                    if inter_area > overlap_threshold * o_area:
                        overlap = True
                        break

        if not overlap:
            result.append(block)

    return result


def sort_blocks_reading_order(blocks: list[PageBlock]) -> list[PageBlock]:
    """Sort blocks by reading order using recursive XY-cut."""
    with_bbox = [b for b in blocks if b.bbox is not None]
    without_bbox = [b for b in blocks if b.bbox is None]

    def _bbox(block: PageBlock) -> BBox:
        assert block.bbox is not None
        return block.bbox

    def xycut_sort(items: list[PageBlock], x_gap=5.0, y_gap=5.0) -> list[PageBlock]:
        if not items:
            return []
        if len(items) == 1:
            return items

        # 1. Horizontal cuts (split by Y gaps into rows)
        y_intervals = sorted([(_bbox(b).y0, _bbox(b).y1) for b in items])
        y_merged: list[list[float]] = []
        for start, end in y_intervals:
            if not y_merged:
                y_merged.append([start, end])
            else:
                last = y_merged[-1]
                # Allow a small negative gap (overlap) to be merged, require actual gap to cut
                if start <= last[1] + y_gap:
                    last[1] = max(last[1], end)
                else:
                    y_merged.append([start, end])

        if len(y_merged) > 1:
            bands: list[list[PageBlock]] = [[] for _ in y_merged]
            for b in items:
                for i, (start, end) in enumerate(y_merged):
                    bb = _bbox(b)
                    if bb.y0 <= end + y_gap and bb.y1 >= start - y_gap:
                        bands[i].append(b)
                        break
            # Items could theoretically miss due to floats, safeguard:
            if sum(len(b) for b in bands) == len(items):
                result: list[PageBlock] = []
                for band in bands:
                    result.extend(xycut_sort(band, x_gap, y_gap))
                return result

        # 2. Vertical cuts (split by X gaps into columns)
        x_intervals = sorted([(_bbox(b).x0, _bbox(b).x1) for b in items])
        x_merged: list[list[float]] = []
        for start, end in x_intervals:
            if not x_merged:
                x_merged.append([start, end])
            else:
                last = x_merged[-1]
                if start <= last[1] + x_gap:
                    last[1] = max(last[1], end)
                else:
                    x_merged.append([start, end])

        if len(x_merged) > 1:
            columns: list[list[PageBlock]] = [[] for _ in x_merged]
            for b in items:
                for i, (start, end) in enumerate(x_merged):
                    bb = _bbox(b)
                    if bb.x0 <= end + x_gap and bb.x1 >= start - x_gap:
                        columns[i].append(b)
                        break
            if sum(len(c) for c in columns) == len(items):
                result = []
                for col in columns:
                    result.extend(xycut_sort(col, x_gap, y_gap))
                return result

        # 3. No clean cuts, fallback to row-major. A cluster made only of
        # formula fragments is one equation split left-to-right by the PDF;
        # sorting those by y would put the sum symbol before its prefix.
        if all(b.type == BlockType.FORMULA for b in items):
            return sorted(items, key=lambda b: _bbox(b).x0)
        return sorted(items, key=lambda b: (round(_bbox(b).y0 / 5) * 5, _bbox(b).x0))

    sorted_with = xycut_sort(with_bbox)
    return sorted_with + without_bbox


_PARA_START_RE = re.compile(
    r"^(?:[A-Z]\.|\d+(?:\.\d+)*[.、]|[（(]\d+[）)]|√|□|注\s*[:：]|图表\s*\d|表\s*\d|图\s*\d|<!--|#)"
)
_PARA_END_RE = re.compile(r"[。！？!?；;]\s*$")
_SHORT_MARKER_RE = re.compile(r"^(?:√|□|☑|☐|■|●).{0,12}$|^(?:适用|不适用)$")


def _join_paragraph_text(left: str, right: str) -> str:
    left = left.rstrip()
    right = right.lstrip()
    if left.endswith("-") and right and right[0].islower():
        return left[:-1] + right
    if left and right and ("\u4e00" <= left[-1] <= "\u9fff") and ("\u4e00" <= right[0] <= "\u9fff"):
        return left + right
    return left + " " + right


def merge_text_paragraphs(blocks: list[PageBlock]) -> list[PageBlock]:
    """Join adjacent text blocks that are visual continuation lines.

    PDF text layers often expose every line as a separate block. That is bad
    for Markdown readability. Merge only when the blocks share a column, are
    vertically adjacent, and neither is a heading/checkbox/caption. Generic
    geometry + text-boundary rules; no document-specific strings.
    """
    if len(blocks) < 2:
        return blocks
    out: list[PageBlock] = []
    for block in blocks:
        if block.type != BlockType.TEXT or not block.text or block.bbox is None or not out:
            out.append(block)
            continue
        prev = out[-1]
        if prev.type != BlockType.TEXT or not prev.text or prev.bbox is None:
            out.append(block)
            continue
        prev_text = prev.text.strip()
        text = block.text.strip()
        if not prev_text or not text:
            out.append(block)
            continue
        if _PARA_START_RE.match(text) or _PARA_START_RE.match(prev_text):
            out.append(block)
            continue
        if _SHORT_MARKER_RE.match(text) or _SHORT_MARKER_RE.match(prev_text):
            out.append(block)
            continue
        if _PARA_END_RE.search(prev_text):
            out.append(block)
            continue
        # Same column and tight vertical gap (line height ~ bbox height).
        prev_h = max(1.0, prev.bbox.y1 - prev.bbox.y0)
        gap = block.bbox.y0 - prev.bbox.y1
        x_shift = abs(block.bbox.x0 - prev.bbox.x0)
        if x_shift > 24 or gap > max(8.0, prev_h * 1.5) or gap < -2.0:
            out.append(block)
            continue
        joined = _join_paragraph_text(prev_text, text)
        out[-1] = PageBlock(
            type=BlockType.TEXT,
            text=joined,
            bbox=BBox(
                x0=min(prev.bbox.x0, block.bbox.x0),
                y0=prev.bbox.y0,
                x1=max(prev.bbox.x1, block.bbox.x1),
                y1=max(prev.bbox.y1, block.bbox.y1),
            ),
            metadata={**(prev.metadata or {}), "merged_paragraph": True},
        )
    return out


def merge_page_content(
    text_blocks: list[PageBlock],
    ocr_blocks: list[PageBlock] | None = None,
    table_blocks: list[PageBlock] | None = None,
    image_placeholders: list[PageBlock] | None = None,
    layout_formulas: list[PageBlock] | None = None,
    needs_ocr: bool = False,
    force_ocr: bool = False,
) -> list[PageBlock]:
    """Merge text/OCR/table/image/formula blocks into a single reading-order list.

    Policy:
    - If ocr_blocks non-empty and (no text_blocks OR needs_ocr OR force_ocr):
      use ocr_blocks + tables + images + formulas, sorted.
    - Else: text_blocks + tables + images + formulas, sorted by bbox.
    """
    ocr_blocks = ocr_blocks or []
    table_blocks = table_blocks or []
    image_placeholders = image_placeholders or []
    layout_formulas = layout_formulas or []

    text_chars = sum(len((b.text or "").strip()) for b in text_blocks)
    ocr_chars = sum(len((b.text or "").strip()) for b in ocr_blocks)
    # Prefer OCR when scanned / empty, or text layer is a stub while OCR is rich
    # (image-heavy pages with partial text extract). Fail closed when OCR is a
    # stub but the text layer still has real content (old_scans regression).
    stub_ocr_win = text_chars < 15 and ocr_chars >= max(25, text_chars * 3)
    want_ocr = bool(ocr_blocks) and (needs_ocr or force_ocr or text_chars == 0 or stub_ocr_win)
    use_ocr = want_ocr and (
        not (needs_ocr or force_ocr)
        or scan_ocr_should_replace_text(text_chars=text_chars, ocr_chars=ocr_chars)
        or text_chars == 0
        or stub_ocr_win
    )

    if use_ocr:
        # Reconcile ocr_blocks with table_blocks using bbox intersection
        valid_ocr = []
        for ocr_block in ocr_blocks:
            if not ocr_block.bbox:
                valid_ocr.append(ocr_block)
                continue

            overlap = False
            for tbl in table_blocks:
                if tbl.bbox:
                    o_bbox = ocr_block.bbox
                    t_bbox = tbl.bbox
                    # intersection
                    ix0 = max(o_bbox.x0, t_bbox.x0)
                    iy0 = max(o_bbox.y0, t_bbox.y0)
                    ix1 = min(o_bbox.x1, t_bbox.x1)
                    iy1 = min(o_bbox.y1, t_bbox.y1)
                    if ix1 > ix0 and iy1 > iy0:
                        inter_area = (ix1 - ix0) * (iy1 - iy0)
                        o_area = (o_bbox.x1 - o_bbox.x0) * (o_bbox.y1 - o_bbox.y0)
                        if o_area > 0 and inter_area > 0.4 * o_area:
                            overlap = True
                            break
            if not overlap:
                valid_ocr.append(ocr_block)

        extras = unique_supplement_blocks(valid_ocr, list(text_blocks)) if (needs_ocr or force_ocr) else []
        merged = valid_ocr + extras + list(table_blocks) + list(image_placeholders) + list(layout_formulas)
    else:
        if want_ocr and ocr_blocks:
            # Fail-closed scan: keep text, append unique OCR (present recovery)
            extras = unique_supplement_blocks(list(text_blocks), list(ocr_blocks))
            text_blocks = list(text_blocks) + extras
        formula_blocks = [
            b
            for b in ocr_blocks
            if b.type == BlockType.FORMULA
            and (not b.metadata or b.metadata.get("formula_meta", {}).get("display", True))
        ]
        reconciled_text = reconcile_text_with_tables(list(text_blocks), list(table_blocks))
        reconciled_text = reconcile_text_with_bboxes(
            reconciled_text, list(table_blocks) + formula_blocks + list(layout_formulas)
        )
        merged = (
            reconciled_text + formula_blocks + list(table_blocks) + list(image_placeholders) + list(layout_formulas)
        )

    return merge_text_paragraphs(sort_blocks_reading_order(merged))


# Cap Pix2Text/image formula OCR per document (balanced wall-time).
# Pure text promote / fake filters remain unlimited (zero extra cost).
_MAX_FORMULA_OCR_PER_DOC = 4
MAX_FORMULA_OCR_QUALITY = 16
# Below this OCR char count on a scanned page, keep the text layer (fail closed).
SCAN_OCR_MIN_CHARS = 40


def _norm_chars(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def unique_supplement_blocks(
    primary: list[PageBlock],
    secondary: list[PageBlock],
) -> list[PageBlock]:
    """TEXT blocks from *secondary* whose content is missing in *primary*.

    Used for ``present`` recovery: keep unique digital tokens when OCR is the
    primary stream, and unique OCR lines when failing closed to the text layer.
    """
    prim = _norm_chars("".join(b.text or "" for b in primary))
    extra: list[PageBlock] = []
    for block in secondary:
        if block.type != BlockType.TEXT:
            continue
        blob = _norm_chars(block.text or "")
        if len(blob) < 8:
            continue
        if blob in prim:
            continue
        head = blob[:24]
        if head and head in prim:
            continue
        extra.append(block)
    return extra


def scan_ocr_should_replace_text(*, text_chars: int, ocr_chars: int) -> bool:
    """Whether scan OCR is rich enough to replace the embedded text layer."""
    if ocr_chars <= 0:
        return False
    if ocr_chars < SCAN_OCR_MIN_CHARS and text_chars >= SCAN_OCR_MIN_CHARS:
        return False
    return True


def _has_standalone_short_line(text: str) -> bool:
    """A short equation line followed by a continuation line is split, not
    folded into one display formula (``w=0`` / ``= 0 ⇒ ...``)."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if len(lines) < 2 or len(lines[0]) > 6 or "=" not in lines[0]:
        return False
    return lines[1].startswith(("=", "+", "-", "⇒", "="))


def _looks_like_numeric_table_text(text: str) -> bool:
    """Table rows of labels/numbers must not be promoted to one formula.

    A formula block is normally 1–3 lines. A 4+ line block with several short
    numeric rows is a table fragment (e.g. CAPM 数值示例 A/B/C rows).
    """
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if len(lines) < 4:
        return False
    numeric = sum(1 for line in lines if len(line) <= 24 and re.search(r"\d", line))
    labels = sum(1 for line in lines if len(line) <= 6 and re.fullmatch(r"[A-Za-z一二三四五六七八九十]+", line))
    return numeric >= 3 and (labels >= 1 or numeric >= len(lines) * 0.6)


def promote_formulas(
    blocks: list[PageBlock],
    recognizer: FormulaRecognizer | None = None,
    crop_callback: Callable[[BBox], bytes] | None = None,
    ocr_budget_box: list[int] | None = None,
) -> list[PageBlock]:
    """Promote formula lines within TEXT blocks to FORMULA blocks, and OCR existing FORMULA blocks.

    ``ocr_budget_box`` is a one-element list holding the remaining image-OCR
    allowance shared across pages. When None, a fresh per-call budget of
    ``_MAX_FORMULA_OCR_PER_DOC`` is used (tests / standalone).
    """
    new_blocks = []
    if ocr_budget_box is None:
        ocr_budget_box = [_MAX_FORMULA_OCR_PER_DOC if recognizer and crop_callback else 0]
    elif not (recognizer and crop_callback):
        ocr_budget_box = [0]
    for block in blocks:
        if block.type == BlockType.FORMULA:
            if not block.text and recognizer and crop_callback and block.bbox and ocr_budget_box[0] > 0:
                try:
                    img_bytes = crop_callback(block.bbox)
                    ocr_budget_box[0] -= 1
                    meta = recognizer.recognize(img_bytes)
                    if meta and not is_fake_formula(sanitize_model_latex(meta.latex)):
                        block.text = sanitize_model_latex(meta.latex)
                        block.confidence = meta.confidence
                        block.metadata = block.metadata or {}
                        block.metadata["formula_meta"] = FormulaMeta(
                            latex=sanitize_model_latex(meta.latex),
                            source=meta.source or "paddle_formula",
                            display=True,
                            eq_number=None,
                        ).model_dump()
                        new_blocks.append(block)
                    elif meta and is_fake_formula(sanitize_model_latex(meta.latex)):
                        logger.info("Detected fake formula from layout model: %s", meta.latex)
                        # Drop junk formula blocks entirely (no empty $$ shells)
                        continue
                    else:
                        # No usable latex — drop empty formula region
                        continue
                except Exception as e:
                    logger.warning("Layout formula OCR failed: %s", e)
                    continue
            elif not block.text:
                # Empty formula placeholder — do not emit junk shells
                continue
            elif is_fake_formula(block.text):
                continue
            else:
                new_blocks.append(block)
            continue

        if block.type != BlockType.TEXT or not block.text:
            new_blocks.append(block)
            continue

        has_cjk = bool(re.search(r"[\u4e00-\u9fff]", block.text))
        if re.match(r"^\s*\[\d+\]\s+", block.text) and len(re.findall(r"[A-Za-z]{3,}", block.text)) >= 3:
            # Bibliography entries start with [27]; never promote them to a
            # display equation just because of the bracketed number.
            new_blocks.append(block)
            continue
        if _looks_like_numeric_table_text(block.text):
            new_blocks.append(block)
            continue
        if not re.search(r"[A-Za-z\u0370-\u03ff]", block.text) and len(re.findall(r"\d", block.text)) >= 3:
            # Numeric-only table cell (3% + 0.8 × 7% = 8.6%), not a formula.
            new_blocks.append(block)
            continue

        if not has_cjk and is_likely_formula(block.text) and not _has_standalone_short_line(block.text):
            # Promote whole block to formula if not caught by layout
            block.type = BlockType.FORMULA
            block.text = to_latex_approx(block.text)
            # Re-process it in the next loop or just handle it here
            if (
                recognizer
                and crop_callback
                and block.bbox
                and ocr_budget_box[0] > 0
                and needs_model_refinement(block.text)
            ):
                try:
                    img_bytes = crop_callback(block.bbox)
                    ocr_budget_box[0] -= 1
                    meta = recognizer.recognize(img_bytes)
                    if meta:
                        if is_fake_formula(sanitize_model_latex(meta.latex)):
                            block.type = BlockType.TEXT
                        else:
                            block.text = sanitize_model_latex(meta.latex)
                            block.metadata = block.metadata or {}
                            block.metadata["formula_meta"] = FormulaMeta(
                                latex=block.text,
                                source=meta.source or "paddle_formula",
                                display=True,
                                eq_number=None,
                            ).model_dump()
                except Exception as e:
                    logger.warning("Heuristic formula OCR failed: %s", e)
            elif block.type == BlockType.FORMULA and not (block.text or "").strip():
                # No OCR budget and no text — drop empty shell
                continue
            new_blocks.append(block)
            continue

        spans = find_formula_lines(block.text)
        if not spans:
            # No formulas, just normalize bullet points
            block.text = normalize_formula_text(block.text)
            new_blocks.append(block)
            continue

        lines = block.text.split("\n")
        n_lines = max(1, len(lines))
        last_idx = 0

        for span in spans:
            # Add preceding text
            if span.start_idx > last_idx:
                text_part = "\n".join(lines[last_idx : span.start_idx])
                if text_part.strip():
                    pre_bbox = block.bbox
                    if block.bbox is not None and n_lines > 1:
                        h = block.bbox.y1 - block.bbox.y0
                        y0_p = block.bbox.y0 + (last_idx / n_lines) * h
                        y1_p = block.bbox.y0 + (span.start_idx / n_lines) * h
                        pre_bbox = BBox(
                            x0=block.bbox.x0,
                            y0=max(block.bbox.y0, y0_p),
                            x1=block.bbox.x1,
                            y1=min(block.bbox.y1, max(y0_p + 2.0, y1_p)),
                        )
                    new_blocks.append(
                        PageBlock(
                            type=BlockType.TEXT,
                            bbox=pre_bbox,
                            text=normalize_formula_text(text_part),
                            confidence=block.confidence,
                        )
                    )

            # Add formula block — slice bbox so fragments keep original order
            formula_text = "\n".join(span.lines)
            if re.search(r"[\u4e00-\u9fff]", formula_text):
                new_blocks.append(
                    PageBlock(
                        type=BlockType.TEXT,
                        bbox=block.bbox,
                        text=normalize_formula_text(formula_text),
                        confidence=block.confidence,
                    )
                )
                last_idx = span.end_idx + 1
                continue
            latex = to_latex_approx(formula_text)
            split_bbox = block.bbox
            if block.bbox is not None and n_lines > 1:
                h = block.bbox.y1 - block.bbox.y0
                y0_prime = block.bbox.y0 + (span.start_idx / n_lines) * h
                y1_prime = block.bbox.y0 + ((span.end_idx + 1) / n_lines) * h
                pad = 2.0
                split_bbox = BBox(
                    x0=block.bbox.x0,
                    y0=max(block.bbox.y0, y0_prime - pad),
                    x1=block.bbox.x1,
                    y1=min(block.bbox.y1, y1_prime + pad),
                )

            if is_trivial_formula_latex(latex):
                new_blocks.append(
                    PageBlock(
                        type=BlockType.TEXT,
                        bbox=split_bbox,
                        text=normalize_formula_text(formula_text),
                        confidence=block.confidence,
                    )
                )
                last_idx = span.end_idx + 1
                continue

            # Extract eq_number if present
            eq_number = None
            m = re.search(r"\(\s*(\d+)\s*\)\s*$", formula_text)
            if m:
                eq_number = m.group(1)

            source: FormulaSource = "l1"
            # L3 image OCR must share the same per-doc budget (was unbounded → multi-minute hangs)
            if (
                recognizer
                and crop_callback
                and block.bbox
                and ocr_budget_box[0] > 0
                and worth_l3_recognition(formula_text, eq_number)
                and needs_model_refinement(latex, eq_number)
            ):
                try:
                    crop_bbox = split_bbox or block.bbox
                    n_lines = len(lines)
                    if n_lines > 1 and block.bbox is not None:
                        h = block.bbox.y1 - block.bbox.y0
                        y0_prime = block.bbox.y0 + (span.start_idx / n_lines) * h
                        y1_prime = block.bbox.y0 + ((span.end_idx + 1) / n_lines) * h
                        pad = 2.0
                        crop_bbox = BBox(
                            x0=block.bbox.x0,
                            y0=max(block.bbox.y0, y0_prime - pad),
                            x1=block.bbox.x1,
                            y1=min(block.bbox.y1, y1_prime + pad),
                        )
                    img_bytes = crop_callback(crop_bbox)
                    ocr_budget_box[0] -= 1
                    meta = recognizer.recognize(img_bytes)
                    if meta:
                        if is_usable_latex(sanitize_model_latex(meta.latex)) and not is_fake_formula(
                            sanitize_model_latex(meta.latex)
                        ):
                            l3_latex = sanitize_model_latex(meta.latex)
                            l1_usable = is_usable_latex(latex) and not is_fake_formula(latex)

                            use_l3 = True
                            if l1_usable:
                                l3_arrays = l3_latex.count("\\begin{array}")
                                l1_arrays = latex.count("\\begin{array}")
                                if l3_arrays > l1_arrays:
                                    use_l3 = False
                                    logger.info("Preferring L1 over noisy L3 formula: %s", l3_latex)

                            if use_l3:
                                latex = l3_latex
                                src = meta.source
                                if src in ("l1", "pix2text", "paddle_formula", "unknown"):
                                    source = cast(FormulaSource, src)
                                else:
                                    source = "unknown"
                        else:
                            logger.info("Rejected noisy L3 formula: %s", meta.latex)
                except Exception as e:
                    logger.warning("L3 formula recognition failed: %s", e)

            if is_fake_formula(latex):
                new_blocks.append(
                    PageBlock(
                        type=BlockType.TEXT,
                        bbox=split_bbox,
                        text=normalize_formula_text(formula_text),
                        confidence=block.confidence,
                    )
                )
            else:
                new_blocks.append(
                    PageBlock(
                        type=BlockType.FORMULA,
                        bbox=split_bbox,
                        text=latex,
                        confidence=block.confidence,
                        metadata={
                            "formula_meta": FormulaMeta(
                                latex=latex, source=source, display=True, eq_number=eq_number
                            ).model_dump()
                        },
                    )
                )

            last_idx = span.end_idx + 1

        # Add remaining text
        if last_idx < len(lines):
            text_part = "\n".join(lines[last_idx:])
            if text_part.strip():
                new_blocks.append(
                    PageBlock(
                        type=BlockType.TEXT,
                        bbox=block.bbox,
                        text=normalize_formula_text(text_part),
                        confidence=block.confidence,
                    )
                )

    # Final demote: never leave fake FORMULA blocks in the document graph
    cleaned: list[PageBlock] = []
    for b in new_blocks:
        if b.type == BlockType.FORMULA and is_fake_formula((b.text or "").strip()):
            cleaned.append(
                PageBlock(
                    type=BlockType.TEXT,
                    bbox=b.bbox,
                    text=normalize_formula_text(b.text or ""),
                    confidence=b.confidence,
                )
            )
        else:
            cleaned.append(b)
    return cleaned


_TRAILING_OP_RE = re.compile(r"(?:[=+\-*/<>≤≥·×÷,;]|\\[a-z]+\s*|\()\s*$")
_LEADING_OP_RE = re.compile(r"^\s*(?:[=+\-*/<>≤≥·×÷,;)]|\\[a-z]+)")


def _formula_join(left: PageBlock, right: PageBlock) -> str | None:
    """How to join two formula blocks sharing one equation.

    ``"\\n"`` for the next line of the same equation, ``" "`` for an inline
    continuation (a fraction on the right of ``SE(...) =``), ``None`` when the
    two blocks are unrelated and must stay separate.
    """
    if left.bbox is None or right.bbox is None:
        return None
    left_text = (left.text or "").rstrip()
    right_text = (right.text or "").lstrip()
    if not left_text or not right_text:
        return None
    # A summand/operand follows a sum symbol on the same line.
    if "\\sum" in left_text or "\\prod" in left_text:
        left_centre = (left.bbox.y0 + left.bbox.y1) / 2
        right_centre = (right.bbox.y0 + right.bbox.y1) / 2
        if abs(left_centre - right_centre) <= 12:
            return " "
    continues = bool(
        _TRAILING_OP_RE.search(left_text)
        or _LEADING_OP_RE.match(right_text)
        # A fraction is the argument of the preceding function/symbol, but a
        # completed numeric equation (w=0) is not an argument.
        or (right_text.startswith("\\frac") and not re.search(r"[\d%]$", left_text))
    )
    if not continues:
        return None
    gap = right.bbox.y0 - left.bbox.y1
    if -4.0 <= gap <= 6.0:
        return "\n"
    # Same line: the right block starts where the left one ends. Tall blocks
    # (fractions) can have offset centres, so vertical overlap also counts.
    centre_left = (left.bbox.y0 + left.bbox.y1) / 2
    centre_right = (right.bbox.y0 + right.bbox.y1) / 2
    overlap = min(left.bbox.y1, right.bbox.y1) - max(left.bbox.y0, right.bbox.y0)
    min_height = max(1.0, min(left.bbox.y1 - left.bbox.y0, right.bbox.y1 - right.bbox.y0))
    if abs(centre_left - centre_right) <= 12 or overlap / min_height >= 0.3:
        return " "
    return None


def _sort_formula_runs(blocks: list[PageBlock]) -> list[PageBlock]:
    """Order a run of overlapping formula fragments left-to-right.

    PDF text extraction splits a display equation into prefix/sum/operand
    blocks. Reading-order sorting is y-first, which puts the taller sum symbol
    before the prefix; within one visual line these fragments belong by x.
    """
    out: list[PageBlock] = []
    i = 0
    while i < len(blocks):
        if blocks[i].type != BlockType.FORMULA or blocks[i].bbox is None:
            out.append(blocks[i])
            i += 1
            continue
        j = i + 1
        run = [blocks[i]]
        while j < len(blocks) and blocks[j].type == BlockType.FORMULA and blocks[j].bbox is not None:
            prev = run[-1].bbox
            cur = blocks[j].bbox
            assert prev is not None and cur is not None
            if cur.y0 > prev.y1 + 5 or prev.y0 > cur.y1 + 5:
                break
            run.append(blocks[j])
            j += 1
        if len(run) > 1:
            out.extend(sorted(run, key=lambda b: b.bbox.x0 if b.bbox else 0))
        else:
            out.append(blocks[i])
        i = j
    return out


def merge_consecutive_formulas(blocks: list[PageBlock]) -> list[PageBlock]:
    if not blocks:
        return blocks

    merged = []
    current_formula = None

    for block in blocks:
        if block.type == BlockType.FORMULA:
            if current_formula is None:
                current_formula = block
            else:
                meta1 = (current_formula.metadata or {}).get("formula_meta", {}) or {}
                meta2 = (block.metadata or {}).get("formula_meta", {}) or {}

                if meta1.get("display") and meta2.get("display"):
                    eq1 = meta1.get("eq_number")
                    eq2 = meta2.get("eq_number")
                    # Only join when the second block continues the same
                    # equation: adjacent vertically and connected by an
                    # operator. Otherwise two unrelated formulas would be glued.
                    join = _formula_join(current_formula, block)
                    if join is None:
                        merged.append(current_formula)
                        current_formula = block
                        continue

                    if not eq2 or eq1 == eq2 or not eq1:
                        if not eq1 and eq2:
                            meta1["eq_number"] = eq2
                        left = current_formula.text or ""
                        right = block.text or ""
                        current_formula.text = left + join + right

                        if current_formula.bbox and block.bbox:
                            current_formula.bbox.x0 = min(current_formula.bbox.x0, block.bbox.x0)
                            current_formula.bbox.y0 = min(current_formula.bbox.y0, block.bbox.y0)
                            current_formula.bbox.x1 = max(current_formula.bbox.x1, block.bbox.x1)
                            current_formula.bbox.y1 = max(current_formula.bbox.y1, block.bbox.y1)
                        elif block.bbox:
                            current_formula.bbox = block.bbox

                        meta1["latex"] = current_formula.text
                        if current_formula.metadata is None:
                            current_formula.metadata = {}
                        current_formula.metadata["formula_meta"] = meta1
                        continue

                merged.append(current_formula)
                current_formula = block
        else:
            raw_text = (block.text or "").strip()
            eq_match = re.fullmatch(r"[（(]\s*(\d+(?:\.\d+)*)\s*[)）]", raw_text)
            if current_formula is not None and eq_match is None and len(raw_text) <= 20:
                # Footer parses like "(1.25) 11" glue the number to a page footer.
                embedded = re.search(r"[（(]\s*(\d+(?:\.\d+)*)\s*[)）]", raw_text)
                if embedded:
                    eq_match = embedded
            if current_formula is not None and eq_match:
                meta = (current_formula.metadata or {}).get("formula_meta", {}) or {}
                meta["eq_number"] = eq_match.group(1)
                remainder = re.sub(r"[（(]\s*\d+(?:\.\d+)*\s*[)）]", "", raw_text).strip()
                if remainder:
                    block.text = remainder
                else:
                    continue
                if current_formula.metadata is None:
                    current_formula.metadata = {}
                current_formula.metadata["formula_meta"] = meta
                continue
            if current_formula is not None:
                merged.append(current_formula)
                current_formula = None
            merged.append(block)

    if current_formula is not None:
        merged.append(current_formula)

    return merged


def _is_formula_fragment(block: PageBlock, *, max_text_len: int = 60) -> bool:
    """Check if a block looks like a formula fragment (very short, math-heavy)."""
    if not block.bbox:
        return False
    text = (block.text or "").strip()
    if not text:
        return False
    # Complete text-layer equations are not fragments; only short or
    # incomplete/empty formula blocks should be re-OCR'd as a cluster.
    if block.type == BlockType.FORMULA:
        return not text or len(text) <= 40 or needs_model_refinement(text)
    # Short text block with math-like content
    if block.type != BlockType.TEXT:
        return False
    if len(text) > max_text_len:
        return False
    # Count math signals
    import re as _re

    math_chars = len(
        _re.findall(
            r"[=+\-*/<>\(\)\[\]_^{|}~\\−±×÷≤≥∈∉⊆⊂∪∩≈≡⟨⟩∥∑∏∫√∂∇∞⊤αβγδεζηθικλμνξπρστυφχψωΓΔΘΛΞΠΣΦΨΩ]",
            text,
        )
    )
    latin_count = len(_re.findall(r"[a-zA-Z]", text))
    digit_count = sum(1 for c in text if c.isdigit())
    # Check for prose words that indicate it's not a formula
    prose_pattern = (
        r"\b(the|and|for|that|this|with|from|have|are|was|where|which|while|however|also|thus|hence|therefore|"
        r"since|because|we|is|in|it|an|or|of|to|be|by|on|at|as|if|so)\b"
    )
    prose_words = len(_re.findall(prose_pattern, text, _re.IGNORECASE))
    if prose_words >= 2:
        return False
    # If it's very short and has math-like characters, treat as fragment
    total_meaningful = math_chars + latin_count + digit_count
    if total_meaningful > 0 and len(text) <= 30:
        return True
    if math_chars >= 2 and len(text) <= max_text_len:
        return True
    return False


def _bboxes_nearby(a: BBox, b: BBox, *, h_gap: float = 30.0, v_gap: float = 15.0) -> bool:
    """Check if two bboxes are spatially close enough to be part of the same equation."""
    # They should overlap vertically (same row) or be very close vertically
    v_overlap = min(a.y1, b.y1) - max(a.y0, b.y0)
    v_dist = max(a.y0, b.y0) - min(a.y1, b.y1) if v_overlap < 0 else 0
    h_dist = max(a.x0, b.x0) - min(a.x1, b.x1)
    if h_dist < 0:
        h_dist = 0
    return v_dist <= v_gap and h_dist <= h_gap


def _cluster_formula_fragments(
    blocks: list[PageBlock],
    recognizer: FormulaRecognizer,
    crop_callback: Callable[[BBox], bytes],
    ocr_budget_box: list[int] | None = None,
) -> list[PageBlock]:
    """Detect clusters of small adjacent blocks that form a single equation.

    Merge their bboxes and re-OCR the combined region with Pix2Text.
    Uses a greedy approach: once a fragment cluster starts, it absorbs
    nearby fragments even if separated by a non-fragment block, as long
    as that non-fragment is spatially contained within the growing cluster.
    Shares ``ocr_budget_box`` with promote_formulas when provided.
    """
    if len(blocks) < 2:
        return blocks

    # Cap cluster re-OCR (same wall-time concern as promote_formulas L3 path)
    if ocr_budget_box is None:
        ocr_budget_box = [2]
    cluster_ocr_left = ocr_budget_box  # mutate shared box via [0]

    # Identify fragment blocks
    frag_flags = [_is_formula_fragment(b) for b in blocks]

    consumed = [False] * len(blocks)
    result: list[PageBlock] = []
    i = 0
    while i < len(blocks):
        if consumed[i]:
            i += 1
            continue
        if not frag_flags[i]:
            result.append(blocks[i])
            i += 1
            continue

        # Start of a potential cluster — greedily absorb nearby fragments
        cluster_indices = [i]
        # Compute the running envelope bbox of the cluster
        cb = blocks[i].bbox
        if not cb:
            result.append(blocks[i])
            i += 1
            continue
        env_x0, env_y0, env_x1, env_y1 = cb.x0, cb.y0, cb.x1, cb.y1

        j = i + 1
        skipped_non_frags = []  # indices of non-fragment blocks we skipped over
        while j < len(blocks) and not consumed[j]:
            b = blocks[j]
            if not b.bbox:
                j += 1
                continue

            bb = b.bbox
            # Check proximity to the cluster envelope (generous thresholds)
            v_dist = max(0, max(bb.y0, env_y0) - min(bb.y1, env_y1))
            h_dist = max(0, max(bb.x0, env_x0) - min(bb.x1, env_x1))

            if v_dist > 50 or h_dist > 120:
                # Too far — stop extending
                break

            if frag_flags[j]:
                cluster_indices.append(j)
                env_x0 = min(env_x0, bb.x0)
                env_y0 = min(env_y0, bb.y0)
                env_x1 = max(env_x1, bb.x1)
                env_y1 = max(env_y1, bb.y1)
                j += 1
            else:
                # Non-fragment block — check if it's small and contained
                text = (b.text or "").strip()
                if len(text) <= 80:
                    # Allow skipping — it might be a label like "(4)" or prose fragment
                    skipped_non_frags.append(j)
                    j += 1
                else:
                    break

        if len(cluster_indices) >= 3 and cluster_ocr_left[0] > 0:
            # Build merged bbox
            merged_bbox = BBox(x0=env_x0, y0=env_y0, x1=env_x1, y1=env_y1)
            # Try to OCR the merged region (capped — rarer path)
            try:
                img_bytes = crop_callback(merged_bbox)
                cluster_ocr_left[0] -= 1
                meta = recognizer.recognize(img_bytes)
                if (
                    meta
                    and is_usable_latex(sanitize_model_latex(meta.latex))
                    and not is_fake_formula(sanitize_model_latex(meta.latex))
                ):
                    logger.info(
                        "Clustered %d fragments into formula: %s",
                        len(cluster_indices),
                        sanitize_model_latex(meta.latex)[:120],
                    )
                    result.append(
                        PageBlock(
                            type=BlockType.FORMULA,
                            bbox=merged_bbox,
                            text=sanitize_model_latex(meta.latex),
                            confidence=meta.confidence,
                            metadata={
                                "formula_meta": FormulaMeta(
                                    latex=sanitize_model_latex(meta.latex),
                                    source=meta.source or "pix2text",
                                    display=True,
                                    eq_number=None,
                                ).model_dump()
                            },
                        )
                    )
                    # Mark all cluster + skipped blocks as consumed
                    for k in cluster_indices:
                        consumed[k] = True
                    for k in skipped_non_frags:
                        consumed[k] = True
                    i = j
                    continue
            except Exception as e:
                logger.warning("Fragment cluster OCR failed: %s", e)

        # Fallback: emit the first block and advance by 1
        result.append(blocks[i])
        i += 1

    return result


def reconstruct_document_pages(
    pages: list[PageResult],
    formula_backend: str = "auto",
    recognizer: FormulaRecognizer | None = None,
    crop_callback: Callable[[int, BBox], bytes] | None = None,
    formula_ocr_limit: int | None = None,
) -> list[PageResult]:
    """Re-sort blocks within each page by reading order.

    Returns new PageResult objects with sorted blocks; does not mutate input.
    """
    result: list[PageResult] = []
    # Shared formula image-OCR budget for the whole document (not per page).
    if formula_ocr_limit is None:
        formula_ocr_limit = _MAX_FORMULA_OCR_PER_DOC if (recognizer and crop_callback) else 0
    formula_ocr_budget = [int(formula_ocr_limit) if (recognizer and crop_callback) else 0]
    for page in pages:
        valid_blocks = page.blocks
        if formula_backend in ("l0", "l1", "auto", "pix2text"):
            page_crop_cb = None
            if crop_callback:
                page_crop_cb = lambda bbox, p=page.page_num: crop_callback(p, bbox)
            valid_blocks = promote_formulas(
                valid_blocks,
                recognizer=recognizer,
                crop_callback=page_crop_cb,
                ocr_budget_box=formula_ocr_budget,
            )

        # Post-process: PyMuPDF sometimes generates multiple overlapping text blocks for a single equation.
        # This causes promote_formulas to generate overlapping FORMULA and TEXT blocks.
        # 1. Apply NMS to FORMULA blocks
        formula_blocks = [b for b in valid_blocks if b.type == BlockType.FORMULA]
        other_blocks = [b for b in valid_blocks if b.type != BlockType.FORMULA]

        kept_formulas = []
        for fb in formula_blocks:
            if not fb.bbox:
                kept_formulas.append(fb)
                continue
            is_redundant = False
            for kb in kept_formulas:
                if not kb.bbox:
                    continue
                # If fb is heavily contained in kb, or vice versa, keep the larger one
                ix0 = max(fb.bbox.x0, kb.bbox.x0)
                iy0 = max(fb.bbox.y0, kb.bbox.y0)
                ix1 = min(fb.bbox.x1, kb.bbox.x1)
                iy1 = min(fb.bbox.y1, kb.bbox.y1)
                if ix1 > ix0 and iy1 > iy0:
                    inter_area = (ix1 - ix0) * (iy1 - iy0)
                    fb_area = (fb.bbox.x1 - fb.bbox.x0) * (fb.bbox.y1 - fb.bbox.y0)
                    kb_area = (kb.bbox.x1 - kb.bbox.x0) * (kb.bbox.y1 - kb.bbox.y0)
                    # Fraction blocks overlap their parent formula by geometry;
                    # they are parts of the equation, not duplicate extractions.
                    if any(
                        token in (fb.text or "") or token in (kb.text or "") for token in ("\\frac", "\\sum", "\\prod")
                    ):
                        continue
                    # If they overlap by more than 50% of the smaller one's area
                    if inter_area > 0.5 * min(fb_area, kb_area):
                        is_redundant = True
                        # If fb is larger, replace kb with fb
                        if fb_area > kb_area:
                            kept_formulas.remove(kb)
                            kept_formulas.append(fb)
                        break
            if not is_redundant:
                kept_formulas.append(fb)

        # 2. Suppress text blocks that overlap with the kept formulas
        text_blocks = [b for b in other_blocks if b.type == BlockType.TEXT]
        non_text_blocks = [b for b in other_blocks if b.type != BlockType.TEXT]
        reconciled_text = reconcile_text_with_bboxes(text_blocks, kept_formulas)

        sorted_blocks = sort_blocks_reading_order(reconciled_text + kept_formulas + non_text_blocks)

        # 3. Cluster tiny adjacent blocks that are fragments of a single equation.
        # PyMuPDF often splits complex formulas (with super/subscripts) into many
        # independent micro-blocks. We detect clusters, merge bboxes, and re-OCR.
        # Only when formula image-OCR budget remains (cluster shares the doc budget).
        page_text_chars = sum(len(b.text or "") for b in page.blocks)
        if recognizer and crop_callback and formula_ocr_budget[0] > 0 and page.needs_ocr and page_text_chars < 80:
            # Digital text-layer pages already have formula LaTeX; model OCR
            # clusters only add latency/noise there. Scans still get OCR.
            page_crop_cb = lambda bbox, p=page.page_num: crop_callback(p, bbox)
            before = formula_ocr_budget[0]
            sorted_blocks = _cluster_formula_fragments(
                sorted_blocks,
                recognizer,
                page_crop_cb,
                ocr_budget_box=formula_ocr_budget,
            )
            # _cluster may spend budget; no-op if unchanged
            _ = before
        sorted_blocks = _sort_formula_runs(sorted_blocks)
        sorted_blocks = merge_consecutive_formulas(sorted_blocks)
        result.append(
            PageResult(
                page_num=page.page_num,
                blocks=sorted_blocks,
                classification=page.classification,
                needs_ocr=page.needs_ocr,
                width=page.width,
                height=page.height,
            )
        )
    return result

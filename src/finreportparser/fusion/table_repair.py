"""Robust table GFM repair for OCR/structure extraction errors.

Operates *generically* on any Chinese financial-research style table —
not document-specific hardcodes. Goals:

1. Detect glued multi-metric headers (OCR merged several columns into one cell)
2. Split headers via known metric-token lexicon + greedy match
3. Phrase-level OCR confusable corrections (温价→溢价, 讨级→评级, …)
4. Realign row column counts to the header width
5. Prefer higher-quality repaired form when heuristics fire

Called after structure extraction, before ``is_acceptable_table``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from finreportparser.fusion.formula_map import to_latex_approx
from finreportparser.fusion.table_lexicon import (
    _HEADER_TOKENS,
    _OCR_PHRASE_FIXES,
    _STANDARD_FACTOR_HEADERS,
    _STANDARD_FACTOR_HEADERS_WIDE,
)

_CAPTION_ROW_RE = re.compile(r"^\s*(?:表|图|Table|Figure)\s*\d+", re.I)
_FIN_NUMERIC_CELL_RE = re.compile(
    r"^[-+(]?\d[\d,.]*\s*(?:%|亿元|万元|万|亿|元|倍|bp|bps)?[)]?$",
    re.I,
)


# Glued-header fingerprint: one fat cell that looks like several metrics smashed together
_GLUE_HINTS = (
    "年化收益",
    "年化波动",
    "最大回",
    "夏普",
    "RankIC",
    "因子IC",
    "超额",
    "收孟",
    "波暗",
    "W撒",
)


@dataclass
class TableRepairResult:
    gfm: str
    repaired: bool
    actions: list[str]


def _parse_gfm_rows(gfm: str) -> list[list[str]]:
    """Parse GFM rows, joining multi-line cells into their physical row.

    Text-layer extraction can emit a cell containing newlines::

        | 归属于上市公
        司股东的净利
        润 | 74,734,071,550.75 | ... |

    Splitting on every newline turns the value line into a row of its own and
    loses the values. Join continuation lines into the partial row instead.
    """
    raw_lines = [line.strip() for line in (gfm or "").strip().split("\n") if line.strip()]
    if not raw_lines:
        return []

    def _cells(line: str) -> list[str]:
        s = line
        if s.startswith("|"):
            s = s[1:]
        if s.endswith("|"):
            s = s[:-1]
        return [c.strip() for c in s.split("|")]

    def _is_sep(cells: list[str]) -> bool:
        return bool(cells) and all(re.fullmatch(r":?-+:?", c or "") for c in cells)

    sep_widths = [len(_cells(line)) for line in raw_lines if line.startswith("|") and _is_sep(_cells(line))]
    expected = (
        sep_widths[0]
        if sep_widths
        else max((len(_cells(line)) for line in raw_lines if line.startswith("|")), default=0)
    )

    rows: list[list[str]] = []
    current: list[str] | None = None
    current_partial = False
    for line in raw_lines:
        starts = line.startswith("|")
        complete = starts and line.endswith("|")
        if not starts:
            if current is not None and current_partial:
                tail = _cells(line)
                if tail and tail[0]:
                    current[0] = (current[0] + tail[0]).strip()
                current.extend(tail[1:])
                current_partial = not line.endswith("|")
            continue
        cells = _cells(line)
        if _is_sep(cells):
            continue
        if current is None:
            current = cells
            current_partial = not complete
            continue
        if not current_partial and len(current) >= expected:
            rows.append(current)
            current = cells
            current_partial = False
            continue
        # Continuation: append the label tail, then the remaining cells.
        if cells and cells[0]:
            current[0] = (current[0] + cells[0]).strip()
        current.extend(cells[1:])
        current_partial = not complete
    if current is not None:
        rows.append(current)
    return rows


def _rows_to_gfm(rows: list[list[str]]) -> str:
    if not rows:
        return ""
    lines = []
    for i, row in enumerate(rows):
        clean = [" ".join(str(c).split()) for c in row]
        lines.append("| " + " | ".join(clean) + " |")
        if i == 0:
            lines.append("| " + " | ".join(["---"] * len(row)) + " |")
    # If original had separator as row[1] we already emit one after header
    # Drop accidental double separators
    out = []
    prev_sep = False
    for line in lines:
        is_sep = bool(re.match(r"^\|\s*---", line))
        if is_sep and prev_sep:
            continue
        out.append(line)
        prev_sep = is_sep
    return "\n".join(out)


# Locale dual pairs (``6.50% 6,50%``) must not be rewritten by comma→period OCR fix.
_LOCALE_DUAL_TOKEN_RE = re.compile(r"([+-]?\d+)([.,])(\d+)(%?)\s+\1([.,])\3\4")


def apply_ocr_phrase_fixes(text: str) -> str:
    """Apply phrase-level OCR corrections (longest match first)."""
    if not text:
        return text
    out = text
    for wrong, right in _OCR_PHRASE_FIXES:
        if wrong in out:
            out = out.replace(wrong, right)
    # Isolated 评线 (not already 评级)
    out = re.sub(r"(?<!评)评线", "评级", out)
    # 子IC → 因子IC but never touch 因子IC (lookbehind)
    out = re.sub(r"(?<!因)子IC", "因子IC", out)
    out = re.sub(r"因因子IC", "因子IC", out)
    # Collapse residual 信用评级级…
    out = re.sub(r"信用评级级+", "信用评级", out)
    out = re.sub(r"信评级级+", "信用评级", out)
    # OCR tail noise after 规模: 规模模模模…
    out = re.sub(r"规模模+", "规模", out)
    # Protect dual-locale annotations before comma→period rewrite, otherwise
    # ``6.50% 6,50%`` becomes exact-dup ``6.50% 6.50%`` (defeats dualize export).
    dual_slots: list[str] = []

    def _stash_dual(m: re.Match[str]) -> str:
        dual_slots.append(m.group(0))
        return f"\x00LOCALE_DUAL_{len(dual_slots) - 1}\x00"

    out = _LOCALE_DUAL_TOKEN_RE.sub(_stash_dual, out)
    # Numeric punctuation OCR: 1,16 → 1.16 when it looks like a ratio
    out = re.sub(r"\b(\d),(\d{2})\b", r"\1.\2", out)
    for i, original in enumerate(dual_slots):
        out = out.replace(f"\x00LOCALE_DUAL_{i}\x00", original)
    # GenBank accession number OCR: 0Q453597 -> DQ453597
    out = re.sub(r"\b0Q(\d{6})\b", r"DQ\1", out)
    return out


def _greedy_split_header(blob: str, *, min_parts: int = 2) -> list[str] | None:
    """Greedy longest-token match to split a glued header string."""
    s = re.sub(r"\s+", "", blob)
    if len(s) < 4:
        return None
    # Normalize common OCR mess before matching
    s = apply_ocr_phrase_fixes(s)
    # Extra soft fixes for glued-only forms
    s = (
        s.replace("年化收孟率", "年化收益率")
        .replace("平化波暗率", "年化波动率")
        .replace("年化成动率", "年化波动率")
        .replace("最大W撒", "最大回撤")
        .replace("最大重普", "最大回撤")
        .replace("因于IC", "因子IC")
        .replace("超收盖", "超额收益")
        .replace("超收益", "超额收益")
        .replace("子IC", "因子IC")
    )

    parts: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        matched = False
        for tok in _HEADER_TOKENS:
            if s.startswith(tok, i):
                parts.append(tok)
                i += len(tok)
                matched = True
                break
        if matched:
            continue
        # skip junk punctuation between tokens
        if s[i] in "、，,./;；:：|·• ":
            i += 1
            continue
        # unknown fragment: absorb until next known token
        j = i + 1
        while j < n:
            if any(s.startswith(tok, j) for tok in _HEADER_TOKENS):
                break
            j += 1
        frag = s[i:j]
        if frag and frag not in ("的", "与", "及"):
            # drop pure OCR garbage fragments under 2 chars unless alphanumeric
            if len(frag) >= 2 or re.match(r"^[A-Za-z0-9%]+$", frag):
                parts.append(frag)
        i = j

    if len(parts) < min_parts:
        return None
    return parts


# Canonical single-column metric labels. These contain several lexicon tokens
# as substrings (年化 + 夏普) but are one column, not glued columns.
_SINGLE_METRIC_LABELS: frozenset[str] = frozenset(
    {
        "年化收益",
        "年化收益率",
        "年化波动",
        "年化波动率",
        "年化夏普比率",
        "夏普比率",
        "最大回撤",
        "卡玛比率",
        "月度胜率",
        "日度胜率",
        "超额收益",
        "跟踪误差",
        "信息比率",
        "估计方法大类",
        "估计方法小类",
    }
)


def _cell_is_multi_metric(cell: str) -> bool:
    """True if a single header cell contains ≥2 known metric tokens."""
    if not cell or len(cell) < 4:
        return False
    fixed = apply_ocr_phrase_fixes(cell)
    if re.sub(r"\s+", "", fixed) in _SINGLE_METRIC_LABELS:
        return False
    if "|" in fixed:
        return True
    # Space/join of two known metrics: "年化波动率 最大回撤"
    hits = sum(1 for tok in _HEADER_TOKENS if tok in fixed and len(tok) >= 3)
    hits += sum(1 for h in _GLUE_HINTS if h in fixed)
    compact = re.sub(r"\s+", "", fixed)
    # Two year-return labels jammed together
    if len(re.findall(r"20\d{2}年?收益", compact)) >= 2:
        return True
    return hits >= 2 or (len(compact) >= 8 and hits >= 1)


def header_looks_glued(header: list[str]) -> bool:
    """True if header has cells that likely merged several metrics."""
    if not header:
        return False
    non_empty = [c for c in header if c and c != "---"]
    if not non_empty:
        return False
    if any(_cell_is_multi_metric(c) for c in non_empty):
        return True
    # Classic failure: many empty cells + one fat cell
    empty = sum(1 for c in header if not c)
    fat = [c for c in header if len(re.sub(r"\s+", "", c)) >= 12]
    if fat and empty >= 2:
        blob = max(fat, key=len)
        if any(h in blob for h in _GLUE_HINTS):
            return True
    return False


def _expand_header_cells(header: list[str]) -> list[str]:
    """Split *every* multi-metric header cell; drop empties; de-dupe adjacent."""
    expanded: list[str] = []
    for cell in header:
        if not cell or cell == "---":
            continue
        if _cell_is_multi_metric(cell):
            split = _greedy_split_header(cell, min_parts=2)
            if split:
                expanded.extend(split)
                continue
        expanded.append(apply_ocr_phrase_fixes(cell))
    # de-dupe consecutive identical headers (OCR double-read)
    deduped: list[str] = []
    for h in expanded:
        if deduped and deduped[-1] == h:
            continue
        # drop exact later duplicates of RankIC/因子IC when consecutive pattern broken
        deduped.append(h)
    # collapse non-adjacent exact duplicate metric tails (e.g. RankIC ... RankIC)
    seen: set[str] = set()
    final: list[str] = []
    for h in deduped:
        key = h.lower()
        if key in ("rankic", "因子ic", "icir", "rankicir") and key in seen:
            continue
        if key in ("rankic", "因子ic", "icir", "rankicir"):
            seen.add(key)
        final.append(h)
    return final


def _maybe_standard_factor_header(header: list[str], data_cols: int) -> list[str] | None:
    """If row shape matches classic factor table, force canonical headers."""
    if data_cols < 8 or data_cols > 16:
        return None
    blob = "".join(header)
    # Only rewrite headers that are already factor-table shaped. Generic
    # performance tables share words like 年化/回撤/夏普 but have different
    # columns (估计方法, 月度胜率, …); canonicalising them loses real headers.
    identity = ("展示名称", "因子名称", "中性化", "因子IC", "RankIC", "超额收益", "卡玛")
    if not any(tok in blob for tok in identity):
        return None
    signals = ("年化", "回撤", "夏普", "RankIC", "超额", "展示名称", "因子", "中性化", "卡玛")
    if sum(1 for s in signals if s in blob) < 3:
        return None
    # Wide HTSC-style tables with 卡玛 + yearly returns
    if data_cols >= 12 or ("卡玛" in blob and "2022" in blob):
        wide = list(_STANDARD_FACTOR_HEADERS_WIDE)
        if data_cols in (13, 14, 15) or ("卡玛" in blob and data_cols >= 11):
            return wide[: max(data_cols, 14)] if data_cols > 14 else wide
    # Prefer 9-col canonical layout (most common); wider data still maps to 9
    # and body realign will pad/trim.
    if data_cols in (8, 9, 10, 11):
        if data_cols == 8 and "中性化" not in blob:
            return [
                "展示名称",
                "年化收益率",
                "年化波动率",
                "最大回撤",
                "夏普比率",
                "因子IC",
                "RankIC",
                "超额收益",
            ]
        if "中性化" in blob or "展示名称" in blob:
            return list(_STANDARD_FACTOR_HEADERS)
        if "因子名称" in blob:
            return list(_STANDARD_FACTOR_HEADERS_WIDE[:9])
        return list(_STANDARD_FACTOR_HEADERS)
    return None


def _header_row_score(row: list[str]) -> int:
    """Score how likely a row is a factor/metric table header."""
    blob = "".join(row)
    score = 0
    if "因子名称" in blob or "展示名称" in blob:
        score += 4
    for k in (
        "年化收益",
        "年化波动",
        "最大回撤",
        "夏普",
        "RankIC",
        "超额",
        "卡玛",
        "中性化",
        "因子IC",
    ):
        if k in blob:
            score += 1
    if any(_cell_is_multi_metric(c) for c in row if c):
        score += 2
    return score


def _is_junk_table_row(row: list[str]) -> bool:
    """Chart axes, captions, source lines, footers — not data rows."""
    blob = "".join(row)
    if not blob.strip():
        return True
    if "资料来源" in blob or "免责声明" in blob:
        return True
    if "请务必阅读正文之后" in blob or "敬请参阅末页" in blob or "请仔细阅读" in blob:
        return True
    if re.search(r"图表\s*\d+", blob) and _header_row_score(row) < 3:
        return True
    if _CAPTION_ROW_RE.match(blob.strip()):
        return True
    if re.search(r"电话[：:]|传真[：:]|电子邮件", blob):
        return True
    cells = [c for c in row if c and c != "---"]
    # Footnote rows that text extraction merged into the table body.
    # Footnote rows merged into the table body (注1：… / 注：…).
    if re.match(r"^\s*注\s*\d*\s*[：:]", blob.strip()):
        return True
    # Continuation of a wrapped footnote row: prose split across many cells.
    prose_cells = [c for c in cells if re.search(r"[\u4e00-\u9fff]{6,}", c)]
    if len(prose_cells) >= 2 and re.search(r"[，。、；]", blob):
        return True
    # A row made only of long prose cells is wrapped text, not a data row.
    if cells and all(len(c.strip()) >= 20 for c in cells) and not re.search(r"\d[\d,]*\.\d{2}", blob):
        return True
    # Pure date-axis labels: 22-01 22-07 …
    if cells and sum(1 for c in cells if re.fullmatch(r"\d{2}-\d{2}", c.strip())) >= max(2, len(cells) // 2):
        if _header_row_score(row) < 3:
            return True
    return False


def _salvage_factor_body(body: list[list[str]]) -> tuple[list[list[str]], list[str]]:
    """Drop chart/caption junk and start at the real factor header row."""
    actions: list[str] = []
    if not body:
        return body, actions

    # Find best factor-style header among rows
    best_i = None
    best_s = 0
    for i, r in enumerate(body):
        s = _header_row_score(r)
        if s > best_s:
            best_s = s
            best_i = i
    if best_i is not None and best_s >= 4 and best_i > 0:
        body = body[best_i:]
        actions.append(f"salvage_header_row→{best_i}")

    # Drop trailing/leading junk rows that snuck in
    cleaned: list[list[str]] = []
    for i, r in enumerate(body):
        if i == 0:
            cleaned.append(r)
            continue
        if _is_junk_table_row(r):
            actions.append("drop_junk_row")
            continue
        cleaned.append(r)
    return cleaned, actions


def _normalize_year_headers(header: list[str]) -> list[str]:
    """Fix split/glued yearly return headers: '2025 年收益 2026' + '年收益'."""
    out: list[str] = []
    i = 0
    while i < len(header):
        c = header[i]
        compact = re.sub(r"\s+", "", c or "")
        # Two full labels in one cell
        years = re.findall(r"20\d{2}年收益", compact)
        if len(years) >= 2 and "".join(years) == compact:
            out.extend(years)
            i += 1
            continue
        # "2025年收益2026" + next "年收益"
        m = re.match(r"^(20\d{2})年收益(20\d{2})$", compact)
        if m and i + 1 < len(header):
            nxt = re.sub(r"\s+", "", header[i + 1] or "")
            if nxt in ("年收益", "收益"):
                out.append(f"{m.group(1)}年收益")
                out.append(f"{m.group(2)}年收益")
                i += 2
                continue
        # "2025年收益2026" alone → assume next year needs 年收益
        m2 = re.match(r"^(20\d{2})年收益(20\d{2})$", compact)
        if m2:
            out.append(f"{m2.group(1)}年收益")
            out.append(f"{m2.group(2)}年收益")
            i += 1
            continue
        # "2023年收益2024" pattern mid-list without 年 on second
        m3 = re.match(r"^(20\d{2})\s*年\s*收益\s*(20\d{2})$", c or "")
        if (
            m3
            and i + 1 < len(header)
            and re.sub(r"\s+", "", header[i + 1])
            in (
                "年收益",
                "收益",
            )
        ):
            out.append(f"{m3.group(1)}年收益")
            out.append(f"{m3.group(2)}年收益")
            i += 2
            continue
        out.append(c)
        i += 1
    return out


def _median_data_cols(rows: list[list[str]]) -> int:
    data = [r for r in rows[2:] if r and not all(c == "---" for c in r)]
    if not data:
        data = [r for r in rows[1:] if r and not all(re.match(r"^:?-+:?$", c or "") for c in r)]
    lengths = [len([c for c in r if True]) for r in data]
    if not lengths:
        return len(rows[0]) if rows else 0
    lengths.sort()
    return lengths[len(lengths) // 2]


def _pad_or_trim(row: list[str], n: int) -> list[str]:
    if len(row) == n:
        return row
    if len(row) > n:
        # Merge overflow into last cell rather than drop numbers
        head, tail = row[: n - 1], row[n - 1 :]
        return head + [" ".join(tail)]
    return row + [""] * (n - len(row))


# Number token: optional sign, digits, optional . or , fraction, optional %.
# Full number token: optional thousands groups then an optional decimal part.
# Must not split 465,739,076,702.23 into three cells.
_NUM_TOKEN_RE = re.compile(r"[+-]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?:%|亿元|万元|万|亿|元|倍)?")
# Locale dual annotation produced by dualize_decimal_cells (export-only).
_LOCALE_DUAL_RE = re.compile(r"^([+-]?\d+)([.,])(\d+)(%?)\s+\1([.,])\3\4$")


def _is_locale_dual_cell(cell: str) -> bool:
    """True for dual-locale cells like ``14.09% 14,09%`` (same digits, both seps)."""
    m = _LOCALE_DUAL_RE.fullmatch((cell or "").strip())
    return bool(m and m.group(2) != m.group(5))


def _is_single_numeric_token(cell: str) -> bool:
    """Single US/EU decimal or thousands-separated number — never expand."""
    t = (cell or "").strip()
    if re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?(?:%|亿元|万元|万|亿|元|倍)?", t):
        return True
    return bool(re.fullmatch(r"[+-]?\d+(?:[.,]\d+)?%?", t))


def _split_merged_numeric_cell(cell: str) -> list[str] | None:
    """Split glued numeric cells into two values.

    Handles:
      - ``13.41% -17.69%`` (space-separated)
      - ``7.24%10.11%`` (no separator, common OCR glue)
      - ``8.08%12.83%``

    Does **not** split locale dual annotations or single EU-comma decimals.
    """
    cell = cell.strip()
    if _is_locale_dual_cell(cell) or _is_single_numeric_token(cell):
        return None
    # two percentages/numbers separated by space (US or EU fraction)
    m = re.match(
        r"^([+-]?\d+(?:[.,]\d+)?%?)\s+([+-]?\d+(?:[.,]\d+)?%?)$",
        cell,
    )
    if m and not _is_locale_dual_cell(cell):
        # Reject dual-locale pair (same magnitude, different sep)
        a, b = m.group(1), m.group(2)
        if _is_locale_dual_cell(f"{a} {b}"):
            return None
        return [a, b]
    # glued percentages without separator
    m = re.match(
        r"^([+-]?\d+(?:[.,]\d+)?%)([+-]?\d+(?:[.,]\d+)?%)$",
        cell,
    )
    if m:
        return [m.group(1), m.group(2)]
    return None


def _split_all_numbers(cell: str) -> list[str] | None:
    """Split a cell into all numeric tokens if ≥2 numbers present.

    Also handles benchmark placeholders: ``0.31 0.18 -`` / ``- -10.29% -0.97%``.

    Multi-pass safe: never expands locale dual cells (``14.09% 14,09%``) or
    single European-style decimals (``14,09%``).
    """
    cell = (cell or "").strip()
    if not cell:
        return None
    if _is_locale_dual_cell(cell) or _is_single_numeric_token(cell):
        return None
    parts = _NUM_TOKEN_RE.findall(cell)
    # Compact cell by dropping only whitespace/list seps — keep decimal commas
    # inside numbers so EU singles cannot be "reassembled" from two int parts.
    compact = re.sub(r"[\s，、;/|]+", "", cell)
    if len(parts) >= 2 and "".join(parts) == compact:
        return parts
    # also allow separators between numbers
    if len(parts) >= 2 and re.fullmatch(
        r"[+-]?\d+(?:[.,]\d+)?%?(?:\s+[+-]?\d+(?:[.,]\d+)?%?)+",
        cell,
    ):
        return parts
    # Numbers + lone "-" placeholders (中证转债 / 沪深300 benchmark rows)
    mixed = re.findall(r"[+-]?\d+(?:[.,]\d+)?%?|(?<![\d.,])-(?![\d.,])", cell)
    if len(mixed) >= 2:
        joined = "".join(mixed)
        if joined == compact or re.fullmatch(
            r"(?:[+-]?\d+(?:[.,]\d+)?%?|-|\s)+",
            cell,
        ):
            return mixed
    return _split_merged_numeric_cell(cell)


def _split_bond_codes(cell: str) -> list[str] | None:
    """Split ``127047.SZ 113671.SH 127078.SZ`` into individual tickers."""
    cell = (cell or "").strip()
    if not cell:
        return None
    codes = re.findall(r"\d{6}\.(?:SH|SZ)", cell)
    if len(codes) < 2:
        return None
    # Cell should be mostly codes (+ light separators)
    compact = re.sub(r"[\s,，、;/|]+", "", cell)
    if compact == "".join(codes):
        return codes
    if re.fullmatch(r"(?:\d{6}\.(?:SH|SZ)[\s,，、;/|]*){2,}", cell):
        return codes
    return None


def _split_bond_names(cell: str) -> list[str] | None:
    """Split ``特纸转债 沪工转债 森20转债`` space-separated short names."""
    cell = (cell or "").strip()
    if not cell or " " not in cell:
        return None
    parts = [p for p in re.split(r"[\s,，、;/|]+", cell) if p]
    if len(parts) < 2:
        return None
    # Each token looks like a short bond name
    if all(re.search(r"转债|转\d", p) and len(p) <= 12 for p in parts):
        return parts
    return None


def _expand_cell_tokens(cell: str) -> list[str] | None:
    """Best multi-token expansion for a single cell (codes, names, numbers)."""
    if re.fullmatch(r"\d{4}-\d{1,2}(?:-\d{1,2})?", (cell or "").strip()):
        return None
    return (
        _split_bond_codes(cell) or _split_bond_names(cell) or _split_all_numbers(cell) or _split_name_then_numbers(cell)
    )


def _split_name_then_numbers(cell: str) -> list[str] | None:
    """Split ``复合因子 10.50% 13.53% -21.59%`` → name + numeric tokens."""
    cell = (cell or "").strip()
    if not cell or not re.search(r"\d", cell):
        return None
    m = re.match(
        r"^([A-Za-z\u4e00-\u9fff][A-Za-z0-9\u4e00-\u9fff·\-（）()]{0,24}?)\s+"
        r"([+-]?\d+(?:\.\d+)?%?(?:\s+[+-]?\d+(?:\.\d+)?%?)+)$",
        cell,
    )
    if not m:
        return None
    name = m.group(1).strip()
    nums = re.findall(r"[+-]?\d+(?:\.\d+)?%?", m.group(2))
    if name and len(nums) >= 2:
        return [name, *nums]
    return None


def repair_data_row_merges(row: list[str], target_cols: int) -> list[str]:
    """Expand merged numeric cells and drop empty placeholders to hit *target_cols*.

    Handles: ``9.07% |  | 12.29% -16.33% | …`` → ``9.07% | 12.29% | -16.33% | …``
    and multi-value cells like ``1.17 7.24%``.
    """
    cells = list(row)

    # 0) Expand first-cell "name + numbers" glue (wide factor tables)
    if cells:
        lead = _split_name_then_numbers(cells[0])
        if lead and len(lead) + max(0, len(cells) - 1) <= target_cols + 3:
            cells = lead + cells[1:]

    # 0b) Expand multi-ticker / multi-name cells anywhere in the row
    expanded_codes: list[str] = []
    code_expanded = False
    for cell in cells:
        parts = _expand_cell_tokens(cell)
        if parts and len(parts) > 1:
            expanded_codes.extend(parts)
            code_expanded = True
        else:
            expanded_codes.append(cell)
    if code_expanded:
        cells = expanded_codes

    # 1) Drop empty placeholders first so multi-value cells can expand into
    # the freed slots (common text-layer misalignment).
    nonempty = [c for c in cells if c != ""]
    # Estimate expandable numeric tokens
    token_count = 0
    for c in nonempty:
        parts = _expand_cell_tokens(c)
        token_count += len(parts) if parts else 1
    if token_count >= target_cols and len(nonempty) < len(cells):
        cells = nonempty
    elif len(cells) > target_cols:
        while len(cells) > target_cols and "" in cells:
            cells.remove("")

    # 2) Iteratively expand multi-value cells while under target
    changed = True
    guard = 0
    while changed and guard < 16:
        guard += 1
        changed = False
        next_cells: list[str] = []
        for idx, cell in enumerate(cells):
            remaining_after = len(cells) - idx - 1
            parts = _expand_cell_tokens(cell)
            if parts and len(next_cells) + len(parts) + remaining_after <= target_cols:
                next_cells.extend(parts)
                if len(parts) > 1:
                    changed = True
            else:
                next_cells.append(cell)
        cells = next_cells

    while len(cells) > target_cols and "" in cells:
        cells.remove("")

    # Mid-row empty placeholders that shift numeric columns:
    # [YTM, 评级…, "", 14.17%, 11.99%, …] with target 9 → drop empties when
    # nonempty already matches target width.
    if "" in cells:
        nonempty = [c for c in cells if c != ""]
        empty_n = len(cells) - len(nonempty)
        if empty_n <= 2 and len(nonempty) == target_cols and any(any(ch.isdigit() for ch in c) for c in nonempty):
            cells = nonempty

    return _pad_or_trim(cells, target_cols)


def _drop_empty_columns(
    header: list[str],
    data_rows: list[list[str]],
) -> tuple[list[str], list[list[str]], int]:
    """Remove columns that are empty in header and every data row.

    Keeps at least 2 columns. Returns (header, data_rows, n_dropped).
    """
    if not header:
        return header, data_rows, 0
    width = max([len(header)] + [len(r) for r in data_rows] or [0])
    if width <= 2:
        return header, data_rows, 0

    # Normalize widths
    header = list(header) + [""] * (width - len(header))
    data_rows = [list(r) + [""] * (width - len(r)) for r in data_rows]

    keep: list[int] = []
    for col in range(width):
        cells = [header[col]] + [r[col] for r in data_rows]
        if any((c or "").strip() for c in cells):
            keep.append(col)

    if len(keep) < 2 or len(keep) == width:
        return header[:width], [r[:width] for r in data_rows], 0

    new_header = [header[i] for i in keep]
    new_data = [[r[i] for i in keep] for r in data_rows]
    return new_header, new_data, width - len(keep)


_YEAR_CELL_RE = re.compile(r"^\d{4}$")
_YEAR_MONTH_CELL_RE = re.compile(r"^\d{4}-\d{1,2}$")
_MONTH_CELL_RE = re.compile(r"^-\d{1,2}$")


def _join_split_date_cells(rows: list[list[str]]) -> tuple[list[list[str]], bool]:
    """Rejoin ``2008 | -04`` cells into ``2008-04``.

    Text extraction sometimes splits a date at the hyphen into separate cells.
    This is a general date-token repair, not a document-specific rule.
    """
    changed = False
    out: list[list[str]] = []
    for row in rows:
        cells = [(cell or "").strip() for cell in row]
        pairs = sum(
            1
            for i in range(len(cells) - 1)
            if (_YEAR_CELL_RE.fullmatch(cells[i]) or _YEAR_MONTH_CELL_RE.fullmatch(cells[i]))
            and _MONTH_CELL_RE.fullmatch(cells[i + 1])
        )
        merged: list[str] = []
        i = 0
        while i < len(cells):
            cell = cells[i]
            if i + 1 < len(cells):
                nxt = cells[i + 1]
                # A lone year|negative-value pair is ambiguous (e.g. 2023|-5).
                # Join when the row is clearly a date series, or the month has a
                # leading zero; otherwise leave financial negatives untouched.
                date_like = pairs >= 2 or bool(re.fullmatch(r"-0[1-9]", nxt))
                if (
                    date_like
                    and (_YEAR_CELL_RE.fullmatch(cell) or _YEAR_MONTH_CELL_RE.fullmatch(cell))
                    and _MONTH_CELL_RE.fullmatch(nxt)
                ):
                    merged.append(cell + nxt)
                    changed = True
                    i += 2
                    continue
            merged.append(cell)
            i += 1
        out.append(merged)
    return out, changed


def latexify_formula_table(gfm: str) -> str:
    """Normalize Unicode math in formula-table cells for Markdown export."""
    lines: list[str] = []
    for line in (gfm or "").splitlines():
        if not line.strip().startswith("|"):
            lines.append(line)
            continue
        if "---" in line:
            lines.append(line)
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        out: list[str] = []
        for cell in cells:
            if re.search(r"[∑√∆∈≤≥∏∫]|\\[A-Za-z]+", cell):
                cell = to_latex_approx(cell)
                cell = re.sub(r"\\sum\s+([A-Za-z])\s+([A-Za-z]+)=(\d+)", r"\\sum_{\2=\3}^{\1}", cell)
                cell = re.sub(r"\\sum\s+([A-Za-z]+)\s+([A-Za-z]+)=(\d+)", r"\\sum_{\2=\3}^{\1}", cell)
                cell = re.sub(r"\\Delta\s+(Long|Short)([a-z]+)", r"\\Delta \1_{\2}", cell)
                cell = cell.replace("（", "(").replace("）", ")")
                if cell and "$" not in cell:
                    cell = f"${cell}$"
            out.append(cell)
        lines.append("| " + " | ".join(out) + " |")
    return "\n".join(lines)


def repair_table_gfm(gfm: str) -> TableRepairResult:
    """Main entry: return repaired GFM + audit trail."""
    if not gfm or not gfm.strip():
        return TableRepairResult(gfm=gfm or "", repaired=False, actions=[])

    actions: list[str] = []
    rows = _parse_gfm_rows(gfm)
    rows, joined_dates = _join_split_date_cells(rows)
    if joined_dates:
        actions.append("join_split_date_cells")
    if len(rows) < 2:
        fixed = apply_ocr_phrase_fixes(gfm)
        return TableRepairResult(
            gfm=fixed,
            repaired=fixed != gfm,
            actions=["phrase_fix"] if fixed != gfm else [],
        )

    def _nonempty_count(r: list[str]) -> int:
        return sum(1 for c in r if c and c != "---")

    def _looks_like_header_row(r: list[str]) -> bool:
        return _header_row_score(r) >= 3

    # Drop separator rows
    body = [r for r in rows if not (r and all(c == "---" or re.match(r"^:?-+:?$", c or "") for c in r))]
    if len(body) < 2:
        fixed = apply_ocr_phrase_fixes(gfm)
        return TableRepairResult(gfm=fixed, repaired=fixed != gfm, actions=[])

    # A leading "表12：…" / "图3：…" row is a caption, never a table header.
    while body and _CAPTION_ROW_RE.match("".join(body[0]).strip()):
        body = body[1:]
        actions.append("drop_caption_row")
    if len(body) < 2:
        fixed = apply_ocr_phrase_fixes(gfm)
        return TableRepairResult(gfm=fixed, repaired=bool(actions), actions=list(dict.fromkeys(actions)))

    # Salvage: chart axes / dual-panel captions often prepended to real factor tables
    body, salvage_actions = _salvage_factor_body(body)
    actions.extend(salvage_actions)
    if len(body) < 2:
        fixed = apply_ocr_phrase_fixes(gfm)
        return TableRepairResult(gfm=fixed, repaired=fixed != gfm, actions=actions)

    # Flatten multi-row headers (dual-panel tables: 日均/成交额 split across
    # rows). Only when no numeric/code data appears before the first data row.
    def _looks_like_data_row(row: list[str]) -> bool:
        blob = "".join(row)
        if re.search(r"\d{6}\.(?:SZ|SH)", blob):
            return True
        nums = sum(1 for c in row if _FIN_NUMERIC_CELL_RE.match((c or "").strip()))
        return nums >= 2

    first_data = next(
        (i for i, row in enumerate(body) if _looks_like_data_row(row) and any((c or "").strip() for c in row)),
        len(body),
    )
    if 2 <= first_data < len(body) and first_data <= 4:
        width = max(len(r) for r in body[:first_data])
        header_rows = [
            [(row[col] if col < len(row) else "").strip() for col in range(width)] for row in body[:first_data]
        ]
        # Fill only a genuinely blank parent cell above a child header, e.g.
        #   2022年12月31日 | (blank)      -> 2022年12月31日 | 2022年12月31日
        #                  | 调整前 | 调整后          调整前 | 调整后
        for row_idx in range(len(header_rows) - 1):
            row = header_rows[row_idx]
            child = header_rows[row_idx + 1]
            for col in range(1, width):
                if row[col] or not row[col - 1] or not child[col]:
                    continue
                row[col] = row[col - 1]
        flat_header: list[str] = []
        for col in range(width):
            parts: list[str] = []
            for row in header_rows:
                cell = row[col]
                if cell and cell not in parts:
                    parts.append(cell)
            flat_header.append(" ".join(parts))
        body = [flat_header] + body[first_data:]
        actions.append(f"flatten_header_rows→{first_data}")

    # Skip title/caption rows mistaken as header (e.g. "图表5：主要单因子…")
    header_idx = 0
    if (
        len(body) >= 3
        and _nonempty_count(body[0]) <= 3
        and _looks_like_header_row(body[1])
        and not _looks_like_header_row(body[0])
    ):
        header_idx = 1
        actions.append("skip_title_row")

    header = [apply_ocr_phrase_fixes(c) for c in body[header_idx]]
    if header != body[header_idx]:
        actions.append("header_phrase_fix")

    data_rows: list[list[str]] = []
    for r in body[header_idx + 1 :]:
        if _is_junk_table_row(r):
            actions.append("drop_junk_data_row")
            continue
        fixed_r = [apply_ocr_phrase_fixes(c) for c in r]
        if fixed_r != r:
            actions.append("body_phrase_fix")
        data_rows.append(fixed_r)

    if not data_rows:
        fixed = apply_ocr_phrase_fixes(gfm)
        return TableRepairResult(gfm=fixed, repaired=bool(actions), actions=list(dict.fromkeys(actions)))

    # Token-aware width: expand numeric glues when estimating columns
    def _token_width(r: list[str]) -> int:
        n = 0
        for c in r:
            if not (c or "").strip() or c == "---":
                continue
            parts = _expand_cell_tokens(c)
            n += len(parts) if parts else 1
        return n

    median_cols = _median_data_cols([header] + data_rows) if data_rows else len(header)
    token_widths = sorted(_token_width(r) for r in data_rows)
    if token_widths:
        median_tokens = token_widths[len(token_widths) // 2]
        if median_tokens > median_cols:
            median_cols = median_tokens

    # --- Expand multi-metric cells across the whole header row ---
    if header_looks_glued(header) or any(_cell_is_multi_metric(c) for c in header if c):
        expanded = _expand_header_cells(header)
        if len(expanded) > len([c for c in header if c]):
            header = expanded
            actions.append(f"expand_header_cells→{len(header)}cols")

    # Year-return header splits
    fixed_years = _normalize_year_headers(header)
    if fixed_years != header:
        header = fixed_years
        actions.append("normalize_year_headers")

    # Full-blob resplit when still weak
    non_empty_h = [c for c in header if c]
    if len(non_empty_h) <= 4 and median_cols >= 6:
        blob = "".join(non_empty_h)
        split = _greedy_split_header(blob, min_parts=4)
        if split and len(split) >= max(4, median_cols - 2):
            header = split[:median_cols] if len(split) >= median_cols else split
            actions.append("resplit_header_blob")

    # Canonical factor-table header when shape matches
    std = _maybe_standard_factor_header(header, max(median_cols, len(header)))
    if std is not None and (
        header_looks_glued(header)
        or any(_cell_is_multi_metric(c) for c in header if c)
        or len([c for c in header if c]) < median_cols - 1
        or any(a.startswith("salvage") for a in actions)
    ):
        # Align width to data token median when close
        if abs(len(std) - median_cols) <= 2:
            header = list(std)
            actions.append(f"standard_factor_header→{len(header)}cols")
        elif median_cols >= 12 and len(std) >= 12:
            header = list(std)
            actions.append(f"standard_factor_header→{len(header)}cols")

    target_cols = median_cols if median_cols >= 2 else len(header)
    # Prefer expanded/standard header width when close to data width
    if abs(len(header) - median_cols) <= 1 and len(header) >= 6:
        target_cols = len(header)
    elif len(header) >= median_cols and any(
        a.startswith(("expand_header", "standard_factor", "resplit", "normalize_year")) for a in actions
    ):
        target_cols = len(header)
    elif len(header) in (9, 14) and median_cols >= 8:
        target_cols = len(header)

    # Expand multi-ticker cells in the header (code-list panels)
    hdr_expanded: list[str] = []
    hdr_codes = False
    for c in header:
        codes = _split_bond_codes(c)
        if codes:
            hdr_expanded.extend(codes)
            hdr_codes = True
        else:
            hdr_expanded.append(c)
    if hdr_codes:
        header = hdr_expanded
        actions.append(f"expand_header_codes→{len(header)}cols")

    # Widen target so bond-code / multi-number expansions are not re-collapsed
    max_tw = max([_token_width(header)] + [_token_width(r) for r in data_rows])
    if max_tw > target_cols:
        target_cols = max_tw
        actions.append(f"widen_for_tokens→{target_cols}")

    header = _pad_or_trim(header, target_cols)
    fixed_data = [repair_data_row_merges(r, target_cols) for r in data_rows]
    if any(len(r) != target_cols for r in data_rows):
        actions.append(f"realign_cols→{target_cols}")

    # Drop all-empty trailing columns after realign
    while target_cols > 2 and all(not r[-1] for r in ([header] + fixed_data)):
        header = header[:-1]
        fixed_data = [r[:-1] for r in fixed_data]
        target_cols -= 1
        actions.append("trim_empty_trailing_col")

    # Drop fully empty columns anywhere (text-layer misalignment mid-table)
    header, fixed_data, dropped_mid = _drop_empty_columns(header, fixed_data)
    if dropped_mid:
        target_cols = len(header)
        actions.append(f"drop_empty_cols→{dropped_mid}")

    # Rebuild GFM
    all_rows = [header] + fixed_data
    new_gfm = _rows_to_gfm(all_rows)

    # Final phrase pass on whole string (catches residuals)
    final = apply_ocr_phrase_fixes(new_gfm)
    if final != new_gfm:
        actions.append("final_phrase_fix")
        new_gfm = final

    # NOTE: dual_decimal_locale is intentionally NOT applied here.
    # repair_table_gfm may run multiple times (accept → second-pass → markdown).
    # Dual annotations use a space-separated EU form that phrase-fix converts
    # back to ``.`` and then re-expands into duplicate columns. Apply dual once
    # at final export via ``dualize_decimal_cells`` instead.

    repaired = bool(actions) and new_gfm.strip() != gfm.strip()
    return TableRepairResult(gfm=new_gfm, repaired=repaired, actions=list(dict.fromkeys(actions)))


def _collapse_duplicate_numeric_tokens(cell: str) -> str:
    """Collapse ``0.32% 0.32%`` (exact duplicate tokens) to a single value.

    Locale duals like ``14.09% 14,09%`` (different separators) are kept.
    """
    c = (cell or "").strip()
    if not c or " " not in c:
        return c
    parts = c.split()
    if len(parts) != 2:
        return c
    a, b = parts[0], parts[1]
    if a == b and re.fullmatch(r"[+-]?\d+(?:[.,]\d+)?%?", a):
        return a
    return c


def dualize_decimal_cells(gfm: str) -> str:
    """Annotate locale-sensitive numeric cells with both '.' and ',' forms.

    Only dualizes:
    - percentages (``57.1%`` / ``57,1%``)
    - European-style comma decimals (``57,1`` → also ``57.1``)

    Bare US-style ratios like ``1.17`` / ``0.31`` (common in CN financial
    factor tables) are left unchanged so existing GFM assertions stay stable.

    Call once at final markdown/export — never inside multi-pass repair.
    Idempotent: cells already dualized are left alone.
    Also collapses exact-duplicate tokens (``0.32% 0.32%`` → ``0.32%``).
    """

    def _dual_cell(cell: str) -> str:
        c = _collapse_duplicate_numeric_tokens(cell.strip())
        if not c or c == "---":
            return c
        if _is_locale_dual_cell(c):
            return c
        m = re.fullmatch(r"([+-]?\d{1,3}(?:[ \u00a0]\d{3})*|\d+)([.,])(\d+)(%?)", c)
        if not m:
            return c
        whole, sep, frac, pct = m.groups()
        # Skip bare period decimals without % (factor IC / Sharpe style)
        if sep == "." and pct != "%":
            return c
        other = "," if sep == "." else "."
        alt = f"{whole}{other}{frac}{pct}"
        if alt == c:
            return c
        return f"{c} {alt}"

    lines_out: list[str] = []
    for line in gfm.split("\n"):
        if not line.strip().startswith("|"):
            lines_out.append(line)
            continue
        if re.match(r"^\|\s*---", line.strip()):
            lines_out.append(line)
            continue
        parts = line.strip().split("|")
        mid = [_dual_cell(p) for p in parts[1:-1]]
        lines_out.append("| " + " | ".join(mid) + " |")
    return "\n".join(lines_out)

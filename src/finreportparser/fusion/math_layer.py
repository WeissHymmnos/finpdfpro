"""Rebuild display formulas from PDF text-layer span geometry (no model).

LaTeX-produced PDFs keep formulas as text: TeX math fonts carry the glyphs and
span geometry carries sub/superscript levels. Blocks that are *entirely* math
are rewritten in place — no text block is ever deleted — so prose and reading
order are untouched.
"""

from __future__ import annotations

import re

from finreportparser.fusion.math_unicode import CHAR_MAP, normalize_math_alphanumerics

_MATH_FONT_RE = re.compile(
    r"(?i)(newtxmi|newtxbmi|newtxbsy|newtxex|newtxsy|txmi|txbmi|txbsy|txbmia|txsy|txex|txmia|txsys|cmex|cmsy|cmr\d|cmmi|"
    r"lmmi|lmsy|lmtx|stix|mathjax|euclid|xits|msam|msbm|rsfs|eufm|esint)"
)
_GREEK_RE = re.compile("[\u0370-\u03ff]")
_CJK_RE = re.compile(r"[\u3400-\u9fff]")
_EQ_NO_RE = re.compile(r"^[（(]\s*(\d+(?:\.\d+)*)\s*[)）]$")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b-\x1f]")
_ACCENTS = {"\u02c6": "hat", "\u02dc": "tilde", "\u02c9": "bar", "\u00af": "bar", "\u02d9": "dot"}


def _is_math_font(font: str) -> bool:
    return bool(_MATH_FONT_RE.search(font or ""))


def _convert_glyphs(text: str) -> str:
    return "".join(CHAR_MAP.get(ch, ch) for ch in normalize_math_alphanumerics(text))


def _tidy(latex: str) -> str:
    latex = _CTRL_RE.sub("", latex)
    latex = re.sub(r"(?:\s*\\cdot ){2,}", _cdots, latex)
    latex = _sum_limits(latex)
    latex = re.sub(r"\\sqrt(?![{\[(])", lambda m: "\\sqrt", latex)
    for glyph, cmd in _ACCENTS.items():
        latex = re.sub(
            re.escape(glyph) + r"\s*(\\[A-Za-z]+|[A-Za-z0-9])",
            _accent_before(cmd),
            latex,
        )
        latex = re.sub(
            r"(\\[A-Za-z]+|[A-Za-z0-9])\s*" + re.escape(glyph),
            _accent_after(cmd),
            latex,
        )
    return latex.strip()


def _cdots(_match: re.Match[str]) -> str:
    return " \\cdots "


def _accent_before(cmd: str):
    def _replace(match: re.Match[str]) -> str:
        return f"\\{cmd}{{{match.group(1)}}}"

    return _replace


def _accent_after(cmd: str):
    def _replace(match: re.Match[str]) -> str:
        return f"\\{cmd}{{{match.group(1)}}}"

    return _replace


def line_latex_from_spans(spans: list[dict]) -> str:
    """LaTeX for an already-ordered span run (no math-font gate)."""
    spans = [s for s in spans if (s.get("text") or "").strip()]
    if not spans:
        return ""
    base_size = max(float(s["size"]) for s in spans)
    base_y = float(spans[0]["origin"][1])
    pieces: list[tuple[int, str]] = []
    for span in spans:
        size = float(span["size"])
        y = float(span["origin"][1])
        if size >= base_size * 0.92:
            base_y = y
            level = 0
        else:
            dy = y - base_y
            level = -1 if dy > 0.6 else 1 if dy < -0.6 else 0
        pieces.append((level, _convert_glyphs(span["text"])))
    out: list[str] = []
    current = 0
    buffer: list[str] = []

    def flush() -> None:
        nonlocal buffer
        if not buffer:
            return
        chunk = "".join(buffer)
        out.append(f"_{{{chunk}}}" if current < 0 else f"^{{{chunk}}}" if current > 0 else chunk)
        buffer = []

    for level, text in pieces:
        if level != current:
            flush()
            current = level
        buffer.append(text)
    flush()
    return _tidy("".join(out))


def span_key(span: dict) -> tuple[float, float, str]:
    return (
        round(float(span["origin"][0]), 1),
        round(float(span["origin"][1]), 1),
        span.get("text", ""),
    )


def _wrap_sqrt(latex: str) -> str:
    """Turn ``\\sqrtT`` into ``\\sqrt{T}`` (PDF stores the radicand bare)."""
    return re.sub(r"\\sqrt\s*([A-Za-z0-9])", r"\\sqrt{\1}", latex)


_SUM_LIMIT_RE = re.compile(r"\\sum\s*(?:_\{([^}]*)\})?\s*\^\{([^}]*)\}")


def _sum_limits(latex: str) -> str:
    """``\\sum _{t=1} ^{T}`` → ``\\sum_{t=1}^{T}`` (tight, standard order)."""
    return _SUM_LIMIT_RE.sub(lambda m: f"\\sum_{{{m.group(1) or ''}}}^{{{m.group(2)}}}", latex)


def _stacked_fractions(
    spans: list[dict], used: set[tuple[float, float, str]]
) -> list[tuple[str, tuple[float, float, float, float], set[tuple[float, float, str]]]]:
    """Fractions without a drawn rule (``1`` over ``T``), math fonts only."""
    candidates = [
        s
        for s in spans
        if span_key(s) not in used
        and (_is_math_font(s.get("font", "")) or re.fullmatch(r"\d+(?:\.\d+)?", (s.get("text") or "").strip()))
        and 8.0 <= float(s.get("size") or 0)
        and (s.get("text") or "").strip()
        and not _CJK_RE.search(s.get("text", ""))
    ]
    results = []
    consumed: set[tuple[float, float, str]] = set()
    for top in candidates:
        if span_key(top) in consumed:
            continue
        top_box = top.get("bbox")
        if not top_box:
            continue
        top_cx = (float(top_box[0]) + float(top_box[2])) / 2
        for bottom in candidates:
            if bottom is top or span_key(bottom) in consumed:
                continue
            bottom_box = bottom.get("bbox")
            if not bottom_box:
                continue
            bottom_cx = (float(bottom_box[0]) + float(bottom_box[2])) / 2
            gap = float(bottom_box[1]) - float(top_box[3])
            if not (1.5 <= gap <= 4.5) or abs(top_cx - bottom_cx) > 1.5:
                continue
            top_text = (top.get("text") or "").strip()
            bottom_text = (bottom.get("text") or "").strip()
            top_text = _convert_glyphs(top_text)
            bottom_text = _convert_glyphs(bottom_text)
            if not re.fullmatch(r"\d+(?:\.\d+)?", top_text):
                continue
            if not re.fullmatch(r"[A-Za-z\u0370-\u03ff]", bottom_text):
                continue
            if not (_is_math_font(top.get("font", "")) or _is_math_font(bottom.get("font", ""))):
                continue
            latex = f"\\frac{{{top_text}}}{{{bottom_text}}}"
            xs = [float(top_box[0]), float(bottom_box[0])]
            ys = [float(top_box[1]), float(bottom_box[1])]
            bbox = (
                min(xs),
                min(ys),
                max(float(top_box[2]), float(bottom_box[2])),
                max(float(bottom_box[3]), float(bottom_box[3])),
            )
            keys = {span_key(top), span_key(bottom)}
            consumed |= keys
            results.append((latex, bbox, keys))
            break
    return results


def _rule_covers(x0: float, x1: float, spans: list[dict]) -> bool:
    """The rule's x-range must overlap the spans' x-extent."""
    if not spans:
        return False
    span_x0 = min(float(s["origin"][0]) for s in spans)
    span_x1 = max(float(s.get("bbox", (0, 0, 0, 0))[2]) if s.get("bbox") else float(s["origin"][0]) + 1 for s in spans)
    return max(x0, span_x0) < min(x1, span_x1)


def fraction_candidates(
    spans: list[dict],
    rules: list[tuple[float, float, float]],
) -> list[tuple[str, tuple[float, float, float, float], set[tuple[float, float, str]]]]:
    """Rebuild ``\\frac`` from spans above/below a horizontal rule.

    Span origins (not block boxes) decide the numerator/denominator split, so
    this works even when PyMuPDF puts both halves in one block. Returns
    ``(latex, bbox, consumed_span_keys)`` per detected fraction.
    """
    results = []
    used: set[tuple[float, float, str]] = set()
    for x0, x1, rule_y in rules:
        above = [
            s for s in spans if 1.5 < rule_y - float(s["origin"][1]) <= 12 and x0 - 4 <= float(s["origin"][0]) <= x1 + 4
        ]
        below = [
            s for s in spans if 1.5 < float(s["origin"][1]) - rule_y <= 12 and x0 - 4 <= float(s["origin"][0]) <= x1 + 4
        ]
        if not above or not below:
            continue
        if any(_CJK_RE.search(s.get("text", "")) for s in above + below):
            continue
        # Table cell numbers are not fractions: require the numerator and
        # denominator to be typeset mostly in math fonts.
        group = above + below
        total_chars = sum(len(s.get("text", "")) for s in group)
        math_chars = sum(len(s.get("text", "")) for s in group if _is_math_font(s.get("font", "")))
        if total_chars == 0 or math_chars / total_chars < 0.3:
            continue
        # A real fraction bar sits directly under/over its glyphs: the rule's
        # x-range must overlap the x-extent of both the numerator and the
        # denominator. Table row separators to the left of a paragraph fail
        # this and must not eat prose.
        if not _rule_covers(x0, x1, above) or not _rule_covers(x0, x1, below):
            continue
        top = line_latex_from_spans(sorted(above, key=lambda s: float(s["origin"][0])))
        bottom = line_latex_from_spans(sorted(below, key=lambda s: float(s["origin"][0])))
        if not top or not bottom:
            continue
        top = top.replace("\\sqrt", "")
        bottom = _wrap_sqrt(bottom)
        latex = f"\\frac{{{top}}}{{{bottom}}}"
        xs = [float(s["origin"][0]) for s in above + below]
        ys = [float(s["origin"][1]) for s in above + below]
        bbox = (min(xs) - 2, min(ys) - 6, max(xs) + 40, max(ys) + 6)
        keys = {span_key(s) for s in above + below}
        used |= keys
        results.append((latex, bbox, keys))

    results.extend(_stacked_fractions(spans, used))
    return results


def _line_latex(spans: list[dict]) -> tuple[str, bool]:
    """LaTeX for one line plus whether the whole line is math."""
    spans = [s for s in spans if (s.get("text") or "").strip()]
    if not spans:
        return "", False
    total = sum(len(s["text"]) for s in spans)
    math_chars = sum(len(s["text"]) for s in spans if _is_math_font(s.get("font", "")))
    text_all = "".join(s["text"] for s in spans)
    if _CJK_RE.search(text_all):
        return "", False
    if total == 0 or math_chars / total < 0.6:
        if not (_GREEK_RE.search(text_all) and math_chars / max(1, total) >= 0.3):
            return "", False

    spans = sorted(spans, key=lambda s: s["origin"][0])
    base_size = max(float(s["size"]) for s in spans)
    base_y = float(spans[0]["origin"][1])
    pieces: list[tuple[int, str]] = []
    for span in spans:
        size = float(span["size"])
        y = float(span["origin"][1])
        if size >= base_size * 0.92:
            base_y = y
            level = 0
        else:
            dy = y - base_y
            level = -1 if dy > 0.6 else 1 if dy < -0.6 else 0
        pieces.append((level, _convert_glyphs(span["text"])))

    out: list[str] = []
    current = 0
    buffer: list[str] = []

    def flush() -> None:
        nonlocal buffer
        if not buffer:
            return
        chunk = "".join(buffer)
        out.append(f"_{{{chunk}}}" if current < 0 else f"^{{{chunk}}}" if current > 0 else chunk)
        buffer = []

    for level, text in pieces:
        if level != current:
            flush()
            current = level
        buffer.append(text)
    flush()
    return _tidy("".join(out)), True


def block_latex(lines: list[dict], bars: list[tuple[float, float, float]] | None = None) -> tuple[str, str | None]:
    """LaTeX for a block of lines; ``bars`` are horizontal fraction rules.

    Returns ``("", None)`` when the block is not pure math, so ordinary text
    blocks are left untouched.
    """
    if len(lines) >= 4:
        numeric_lines = 0
        for line in lines:
            text = "".join(s.get("text", "") for s in line.get("spans") or []).strip()
            if text and re.fullmatch(r"[\d\s.,%()+\-−=]+", text):
                numeric_lines += 1
        if numeric_lines >= 2:
            return "", None

    plain_all = "".join(s.get("text", "") for line in lines for s in line.get("spans") or [])
    prose_words = re.findall(r"[A-Za-z]{3,}", plain_all)
    if len(prose_words) >= 8:
        # A multi-line English abstract/footnote is text, even when it happens
        # to use a Times-like font that looks math-ish to _line_latex.
        return "", None
    if len(prose_words) >= 3 and not re.search(r"[=+−*/<>^_]|\\[A-Za-z]+|∑|∫", plain_all):
        # A one-line English caption/heading (Figure 1: Snippet of ...) is
        # plain text, not a math line merely because it uses CMR.
        return "", None

    collected: list[tuple[str, tuple[float, float, float, float]]] = []
    for line in lines:
        latex, is_math = _line_latex(line.get("spans") or [])
        bbox = line.get("bbox") or (0.0, 0.0, 0.0, 0.0)
        if not is_math:
            plain = "".join(s.get("text", "") for s in line.get("spans") or []).strip()
            if plain and _EQ_NO_RE.match(plain):
                collected.append((plain, tuple(bbox)))
                continue
            return "", None
        collected.append((latex, tuple(bbox)))

    joined_text = "".join(text for text, _ in collected)
    if not re.search(r"[A-Za-z\u0370-\u03ff]", joined_text) and len(re.findall(r"\d", joined_text)) >= 3:
        # A numeric-only "equation" in a table cell (3% + 0.8 × 7% = 8.6%).
        return "", None
    total_len = sum(len(text) for text, _ in collected)
    if total_len < 4:
        return "", None
    if total_len < 8 and not re.search(r"[A-Za-z0-9\u0370-\u03ff]", "".join(t for t, _ in collected)):
        return "", None

    number = None
    if collected:
        match = _EQ_NO_RE.match(collected[-1][0].strip())
        if match:
            number = match.group(1)
            collected = collected[:-1]

    if bars:
        collected = _merge_fractions(collected, bars)
    return "\n".join(text for text, _ in collected if text.strip()), number


def _merge_fractions(
    items: list[tuple[str, tuple[float, float, float, float]]],
    bars: list[tuple[float, float, float]],
) -> list[tuple[str, tuple[float, float, float, float]]]:
    """Turn ``num`` over ``den`` into ``\\frac{num}{den}`` using rule geometry."""
    merged = list(items)
    changed = True
    while changed and len(merged) > 1:
        changed = False
        for index in range(len(merged) - 1):
            top_text, top_box = merged[index]
            bottom_text, bottom_box = merged[index + 1]
            rule = _rule_between(top_box, bottom_box, bars)
            if rule is None:
                continue
            fraction = f"\\frac{{{top_text}}}{{{bottom_text}}}"
            box = (
                min(top_box[0], bottom_box[0]),
                min(top_box[1], bottom_box[1]),
                max(top_box[2], bottom_box[2]),
                max(top_box[3], bottom_box[3]),
            )
            merged[index : index + 2] = [(fraction, box)]
            changed = True
            break
    return merged


def _rule_between(
    top: tuple[float, float, float, float],
    bottom: tuple[float, float, float, float],
    bars: list[tuple[float, float, float]],
) -> tuple[float, float, float] | None:
    """A horizontal rule sitting between two stacked text boxes."""
    for x0, x1, y in bars:
        if not (top[3] - 1.0 <= y <= bottom[1] + 1.0):
            continue
        overlap = min(x1, max(top[2], bottom[2])) - max(x0, min(top[0], bottom[0]))
        if overlap <= 0:
            continue
        narrow = min(max(top[2] - top[0], 1.0), max(bottom[2] - bottom[0], 1.0))
        if overlap / narrow >= 0.5:
            return (x0, x1, y)
    return None


def sum_candidates(
    page_dict: dict,
) -> list[tuple[str, tuple[float, float, float, float], set[tuple[float, float, str]]]]:
    """Build ``\\sum_{lower}^{upper}`` / ``\\prod`` from symbol geometry.

    A symbol is skipped when its PDF block contains CJK prose, and limits are
    accepted only when they are math-font tokens within a tight box around the
    symbol. This prevents an inline ``∑`` in a sentence from swallowing the
    paragraph.
    """
    spans: list[tuple[dict, bool]] = []
    for block in page_dict.get("blocks", []):
        if block.get("type") != 0:
            continue
        block_cjk = any(
            _CJK_RE.search(s.get("text", "")) for line in block.get("lines", []) for s in line.get("spans") or []
        )
        for line in block.get("lines", []):
            for span in line.get("spans") or []:
                if (span.get("text") or "").strip():
                    spans.append((span, block_cjk))

    results = []
    for symbol, block_cjk in spans:
        text = (symbol.get("text") or "").strip()
        if text not in ("∑", "∏") or block_cjk:
            continue
        box = symbol.get("bbox")
        if not box:
            continue
        cx = (float(box[0]) + float(box[2])) / 2
        cy = float(symbol["origin"][1])
        upper: list[dict] = []
        lower: list[dict] = []
        for other, other_cjk in spans:
            if other is symbol or other_cjk:
                continue
            other_text = (other.get("text") or "").strip()
            if not other_text or _CJK_RE.search(other_text):
                continue
            ob = other.get("bbox")
            if not ob:
                continue
            ocx = (float(ob[0]) + float(ob[2])) / 2
            if abs(ocx - cx) > 10 or float(other.get("size") or 0) > 9.0:
                continue
            dy = float(other["origin"][1]) - cy
            if 2 < -dy <= 26:
                upper.append(other)
            elif 2 < dy <= 26:
                lower.append(other)
        if not upper and not lower:
            continue
        above = "".join(s.get("text", "") for s in sorted(upper, key=lambda s: float(s["origin"][0])))
        below = "".join(s.get("text", "") for s in sorted(lower, key=lambda s: float(s["origin"][0])))
        cmd = "\\sum" if text == "∑" else "\\prod"
        if below:
            cmd += f"_{{{_convert_glyphs(below)}}}"
        if above:
            cmd += f"^{{{_convert_glyphs(above)}}}"
        xs = [float(s["bbox"][0]) for s in [symbol, *upper, *lower] if s.get("bbox")]
        ys = [float(s["bbox"][1]) for s in [symbol, *upper, *lower] if s.get("bbox")]
        xe = [float(s["bbox"][2]) for s in [symbol, *upper, *lower] if s.get("bbox")]
        ye = [float(s["bbox"][3]) for s in [symbol, *upper, *lower] if s.get("bbox")]
        keys = {span_key(s) for s in [symbol, *upper, *lower]}
        results.append((cmd, (min(xs), min(ys), max(xe), max(ye)), keys))
    return results


_INLINE_FUNCTION_RE = re.compile(r"^(?:Std|SE|Cov|Var|Rank|max|min|log|ln|exp|Pr|E|P)$")
_INLINE_NUMBER_RE = re.compile(r"^[+-]?\d[\d,.]*(?:%|\\%|\\times)?$")
_INLINE_VAR_RE = re.compile(r"^(?:[a-z]{1,2}|[A-Z])$")


def _inline_glue(span: dict) -> bool:
    """Text-font span that belongs to an adjacent math run (number/function)."""
    if _is_math_font(span.get("font", "")):
        return False
    text = (span.get("text") or "").strip()
    if not text:
        return False
    if _INLINE_FUNCTION_RE.fullmatch(text) or _INLINE_NUMBER_RE.fullmatch(text):
        return True
    # A short Latin variable between math anchors (f, B, x_i) belongs to the
    # run; long words (CAPM, SML) are prose and stay outside.
    if _INLINE_VAR_RE.fullmatch(text):
        return True
    return bool(re.fullmatch(r"[=+\-*/<>≤≥≠≈±×÷·]+", text))


def inline_latex_line(spans: list[dict]) -> str | None:
    """Wrap math-font runs (plus adjacent numbers/functions) in ``$...$``.

    Only applies to lines that also contain CJK prose. Prose Latin words such
    as ``CAPM`` or ``SML`` are text-font and not adjacent to a math anchor, so
    they are never wrapped.
    """
    spans = [s for s in spans if (s.get("text") or "").strip()]
    if not spans:
        return None
    if not any(_CJK_RE.search(s.get("text", "")) for s in spans):
        return None
    if not any(_is_math_font(s.get("font", "")) for s in spans):
        return None
    ordered = sorted(spans, key=lambda s: float(s["origin"][0]))
    groups: list[tuple[int, int]] = []
    for idx, span in enumerate(ordered):
        if not _is_math_font(span.get("font", "")):
            continue
        start = idx
        while start > 0:
            prev = ordered[start - 1]
            gap = float(span["origin"][0]) - float(prev.get("bbox", (0, 0, 0, 0))[2])
            if not _inline_glue(prev) or gap > 3:
                break
            start -= 1
        end = idx
        while end + 1 < len(ordered):
            nxt = ordered[end + 1]
            gap = float(nxt["origin"][0]) - float(ordered[end].get("bbox", (0, 0, 0, 0))[2])
            if not (_is_math_font(nxt.get("font", "")) or _inline_glue(nxt)) or gap > 4:
                break
            end += 1
        if end > start:
            groups.append((start, end))
    if not groups:
        return None
    # Merge overlapping groups.
    merged: list[list[int]] = []
    for start, end in groups:
        if merged and start <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])

    parts: list[str] = []
    cursor = 0
    for start, end in merged:
        parts.append("".join(s.get("text", "") for s in ordered[cursor:start]))
        latex = line_latex_from_spans(ordered[start : end + 1])
        if latex:
            parts.append(f"${latex}$")
        else:
            parts.append("".join(s.get("text", "") for s in ordered[start : end + 1]))
        cursor = end + 1
    parts.append("".join(s.get("text", "") for s in ordered[cursor:]))
    return "".join(parts)

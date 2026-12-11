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
    r"(?i)(newtxmi|newtxsy|newtxex|txmi|txsy|txex|txmia|txsys|cmex|cmsy|cmr\d|cmmi|"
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

    if sum(len(text) for text, _ in collected) < 8:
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

import re
from contextlib import contextmanager
from pathlib import Path

import pymupdf as fitz

from finreportparser.types import BBox, BlockType, PageBlock, PageResult
from finreportparser.utils.text_quality import is_garbled_chinese, is_garbled_english


class EncryptedPdfError(Exception):
    """Raised when a PDF is encrypted and cannot be read."""

    pass


class CorruptPdfError(Exception):
    """Raised when a PDF is corrupt or unreadable."""

    pass


@contextmanager
def open_pdf(path: str | Path) -> fitz.Document:
    """Open a PDF document safely, ensuring it is closed after use."""
    try:
        doc = fitz.open(str(path))
    except Exception as e:
        raise CorruptPdfError(f"Failed to open PDF: {e}") from e

    try:
        if doc.is_encrypted:
            raise EncryptedPdfError(f"PDF is encrypted: {path}")
        yield doc
    finally:
        doc.close()


def _fraction_rules(page: fitz.Page) -> list[tuple[float, float, float]]:
    """Horizontal rule segments that can act as fraction bars.

    Page-wide rules (tables, section separators) are excluded by width; the
    remaining short segments are LaTeX fraction bars.
    """
    rules: list[tuple[float, float, float]] = []
    try:
        drawings = page.get_drawings()
    except Exception:  # pragma: no cover - defensive
        return rules
    for drawing in drawings:
        for item in drawing.get("items", []):
            if item[0] == "l":
                p1, p2 = item[1], item[2]
                if abs(p1.y - p2.y) <= 0.8:
                    x0, x1 = sorted((p1.x, p2.x))
                    if 12 <= x1 - x0 <= 140:
                        rules.append((x0, x1, (p1.y + p2.y) / 2))
            elif item[0] == "re":
                rect = item[1]
                if rect.height <= 1.6 and 12 <= rect.width <= 140:
                    rules.append((rect.x0, rect.x1, (rect.y0 + rect.y1) / 2))
    return rules


def extract_page_text(page: fitz.Page, page_num_1based: int) -> PageResult:
    """Extract text blocks from a single PDF page."""
    page_dict = page.get_text("dict")
    fraction_rules: list[tuple[float, float, float]] | None = None
    fraction_blocks: list[PageBlock] = []
    consumed: set[tuple[float, float, str]] = set()
    blocks = []
    rotated_lines = 0

    # Fractions first: numerator/denominator spans are then skipped when the
    # enclosing text block is rebuilt, so no glyph is emitted twice.
    from finreportparser.fusion.math_layer import fraction_candidates, span_key

    fraction_rules = _fraction_rules(page)
    if fraction_rules:
        page_spans = [
            span
            for block in page_dict.get("blocks", [])
            if block.get("type") == 0
            for line in block.get("lines", [])
            for span in (line.get("spans") or [])
            if (span.get("text") or "").strip()
        ]
        from finreportparser.fusion.math_layer import sum_candidates

        for latex, bbox, keys in fraction_candidates(page_spans, fraction_rules) + sum_candidates(page_dict):
            consumed |= keys
            fraction_blocks.append(
                PageBlock(
                    type=BlockType.FORMULA,
                    bbox=BBox(x0=bbox[0], y0=bbox[1], x1=bbox[2], y1=bbox[3]),
                    text=latex,
                    metadata={
                        "formula_meta": {
                            "latex": latex,
                            "source": "text_layer",
                            "display": True,
                            "eq_number": None,
                        }
                    },
                )
            )

    for block in page_dict.get("blocks", []):
        if block.get("type") == 0:
            bbox = block.get("bbox")
            if not bbox or len(bbox) != 4:
                continue

            text_lines: list[str] = []
            font_sizes: list[float] = []
            kept_lines = []
            for line in block.get("lines", []):
                spans = line.get("spans") or []
                if consumed:
                    spans = [span for span in spans if span_key(span) not in consumed]
                    if not spans:
                        continue
                    line = {**line, "spans": spans}
                kept_lines.append(line)
                direction = line.get("dir", (1.0, 0.0))
                if direction[0] != 1.0 or direction[1] != 0.0:
                    rotated_lines += 1
                # Inline math in prose: wrap math-font runs while keeping CJK.
                from finreportparser.fusion.math_layer import inline_latex_line

                inline = inline_latex_line(spans)
                line_text = (inline if inline is not None else "".join(span.get("text", "") for span in spans)).rstrip()
                if line_text.strip():
                    text_lines.append(line_text)
                for span in spans:
                    try:
                        font_sizes.append(float(span.get("size") or 0))
                    except (TypeError, ValueError):
                        pass

            text = "\n".join(text_lines).strip()
            if not text:
                continue

            # Pure-math blocks: rebuild LaTeX from span geometry (no model).
            if not rotated_lines:
                from finreportparser.fusion.math_layer import block_latex

                latex, eq_number = block_latex(kept_lines, None)
                if latex:
                    blocks.append(
                        PageBlock(
                            type=BlockType.FORMULA,
                            bbox=BBox(x0=bbox[0], y0=bbox[1], x1=bbox[2], y1=bbox[3]),
                            text=latex,
                            metadata={
                                "formula_meta": {
                                    "latex": latex,
                                    "source": "text_layer",
                                    "display": True,
                                    "eq_number": eq_number,
                                }
                            },
                        )
                    )
                    continue

            avg_font_size = sum(font_sizes) / len(font_sizes) if font_sizes else 0

            blocks.append(
                PageBlock(
                    type=BlockType.TEXT,
                    bbox=BBox(x0=bbox[0], y0=bbox[1], x1=bbox[2], y1=bbox[3]),
                    text=text,
                    metadata={"font_size": avg_font_size},
                )
            )

    # Reading order: top→bottom, left→right with finer y buckets for dual-column covers
    blocks.sort(
        key=lambda b: (
            round((b.bbox.y0 if b.bbox else 0) / 6) * 6,
            b.bbox.x0 if b.bbox else 0,
        )
    )

    full_text = "\n".join(b.text for b in blocks if b.text)
    needs_ocr = False

    if rotated_lines > 0 and rotated_lines >= sum(1 for b in blocks for _ in (b.text or "").split("\n")) * 0.2:
        needs_ocr = True
    elif not full_text or not full_text.strip():
        needs_ocr = True
    else:
        non_ws_len = len([c for c in full_text if not c.isspace()])
        if non_ws_len > 0:
            if is_garbled_chinese(full_text) or is_garbled_english(full_text):
                needs_ocr = True
            elif re.search(r"(?i)\b(?:table|figure)\s*\d+", full_text) and non_ws_len < 800:
                digit_ratio = sum(1 for c in full_text if c.isdigit()) / max(1, non_ws_len)
                if digit_ratio < 0.02:
                    needs_ocr = True

    blocks.extend(fraction_blocks)

    return PageResult(
        page_num=page_num_1based, blocks=blocks, needs_ocr=needs_ocr, width=page.rect.width, height=page.rect.height
    )


def extract_document_text(path: str | Path) -> list[PageResult]:
    """Extract text from all pages of a PDF document."""
    results = []
    with open_pdf(path) as doc:
        for i, page in enumerate(doc):
            results.append(extract_page_text(page, i + 1))
    return results

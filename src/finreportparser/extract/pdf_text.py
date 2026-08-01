import re
from contextlib import contextmanager
from pathlib import Path

import fitz

from finreportparser.types import BBox, BlockType, PageBlock, PageResult
from finreportparser.utils.text_quality import is_garbled_chinese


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


def extract_page_text(page: fitz.Page, page_num_1based: int) -> PageResult:
    """Extract text blocks from a single PDF page."""
    page_dict = page.get_text("dict")
    blocks = []

    for block in page_dict.get("blocks", []):
        if block.get("type") == 0:
            bbox = block.get("bbox")
            if not bbox or len(bbox) != 4:
                continue

            text_lines: list[str] = []
            font_sizes: list[float] = []
            for line in block.get("lines", []):
                spans = line.get("spans") or []
                if not spans:
                    continue
                # Preserve line breaks between PDF text lines (was "".join → one blob)
                line_text = "".join(span.get("text", "") for span in spans).rstrip()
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

    if full_text:
        non_ws_len = len([c for c in full_text if not c.isspace()])
        if non_ws_len > 20:
            # Force OCR only when Chinese text looks garbled / broken encoding.
            # Pure English / Latin pages have cjk_ratio≈0 and must NOT be flagged —
            # that previously skipped text-layer tables on all academic English PDFs.
            # is_garbled_chinese covers replacement chars and sparse-CJK corruption.
            # Pure English (cjk_ratio≈0) must not force OCR.
            if is_garbled_chinese(full_text):
                needs_ocr = True
            # Image-table academic pages: TABLE/FIGURE caption + almost no digits in body
            # still need OCR/structure for the actual table bitmap.
            elif re.search(r"(?i)\b(?:table|figure)\s*\d+", full_text) and non_ws_len < 800:
                digit_ratio = sum(1 for c in full_text if c.isdigit()) / max(1, non_ws_len)
                if digit_ratio < 0.02:
                    needs_ocr = True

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

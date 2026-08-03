"""Parse method selection — inspired by MinerU ``-m auto|txt|ocr``.

Digital PDFs use the text layer (txt); scanned/garbled pages force OCR.
``auto`` inspects text density + garbled flags and picks per document / page.
"""

from __future__ import annotations

from typing import Literal

from finreportparser.types import PageResult

ParseMethod = Literal["auto", "txt", "ocr"]


def select_document_method(
    pages: list[PageResult],
    *,
    configured: ParseMethod = "auto",
) -> ParseMethod:
    """Pick a document-level default method from configured + page signals.

    Returns one of ``txt`` / ``ocr`` (never ``auto``).
    """
    if configured == "txt":
        return "txt"
    if configured == "ocr":
        return "ocr"

    if not pages:
        return "txt"

    n = len(pages)
    need_ocr_n = sum(1 for p in pages if p.needs_ocr)
    empty_text_n = 0
    rich_text_n = 0
    for p in pages:
        chars = sum(len((b.text or "").strip()) for b in p.blocks)
        if chars < 20:
            empty_text_n += 1
        if chars >= 80 and not p.needs_ocr:
            rich_text_n += 1

    # Mostly empty / OCR-flagged → document prefers OCR
    if n > 0 and (need_ocr_n / n >= 0.5 or empty_text_n / n >= 0.6):
        return "ocr"
    if rich_text_n >= max(1, n // 2):
        return "txt"
    # Mixed: default txt (cheaper); page-level may still OCR
    return "txt"


def page_wants_ocr(
    page: PageResult,
    *,
    method: ParseMethod,
    allow_ocr: bool = True,
) -> bool:
    """Whether this page should run OCR under the selected method."""
    if not allow_ocr:
        return False
    if method == "ocr":
        return True
    if method == "txt":
        return False
    # auto (or residual): follow page needs_ocr / thin text
    chars = sum(len((b.text or "").strip()) for b in page.blocks)
    if page.needs_ocr:
        return True
    if chars < 15:
        return True
    return False

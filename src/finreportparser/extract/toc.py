"""PDF bookmark (outline) extraction with junk-title filtering.

Many broker PDFs embed Word OLE link names (``OLE_LINK*``, ``docStart``) as
bookmarks — those must not appear in the rendered markdown 目录.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

from finreportparser.extract.pdf_text import open_pdf
from finreportparser.types import TocEntry

logger = logging.getLogger(__name__)

# Internal / non-human bookmark titles from Office→PDF exporters
_JUNK_TITLE_RE = re.compile(
    r"(?:"
    r"^OLE_LINK\d*$"
    r"|^docStart$"
    r"|^_Toc\d+$"
    r"|^_Ref\d+$"
    r"|^BM_\d+$"
    r"|^Unnamed$"
    r"|^Bookmark\d*$"
    r"|^Object\s*\d+$"
    r"|^Shape\s*\d+$"
    r"|^TextBox\s*\d+$"
    r")",
    re.I,
)

# Titles that are only a page number or pure punctuation
_PAGE_ONLY_RE = re.compile(r"^[\d\s.\-—–/]+$")


def is_junk_toc_title(title: str | None) -> bool:
    """Return True if *title* should not appear in a human-facing TOC."""
    if title is None:
        return True
    t = title.strip()
    if not t or len(t) > 120:
        return True
    if _JUNK_TITLE_RE.match(t):
        return True
    if _PAGE_ONLY_RE.match(t):
        return True
    # CamelCase internal ids without CJK (OLE remnants already covered)
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,24}", t) and "_" in t:
        if not re.search(r"[a-z]{4,}", t):  # no real English word
            return True
    return False


def filter_toc_entries(entries: list[TocEntry]) -> list[TocEntry]:
    """Drop junk bookmarks; keep useful human titles."""
    kept: list[TocEntry] = []
    for e in entries:
        if is_junk_toc_title(e.title):
            continue
        # Skip entries pointing to invalid pages
        if e.page is not None and int(e.page) < 1:
            continue
        kept.append(e)
    return kept


def extract_toc(pdf_path: str | Path) -> list[TocEntry]:
    """Extract Table of Contents (bookmarks) from a PDF document."""
    try:
        with open_pdf(pdf_path) as doc:
            toc_list = doc.get_toc()
            if not toc_list:
                return []

            entries: list[TocEntry] = []
            for item in toc_list:
                # doc.get_toc() returns [[level, title, page], ...]
                if len(item) >= 3:
                    level, title, page = item[0], item[1], item[2]
                    entries.append(
                        TocEntry(level=int(level), title=str(title), page=int(page))
                    )
            cleaned = filter_toc_entries(entries)
            if len(cleaned) < len(entries):
                logger.debug(
                    "TOC filtered %d junk bookmarks from %s (%d kept)",
                    len(entries) - len(cleaned),
                    pdf_path,
                    len(cleaned),
                )
            return cleaned
    except Exception as e:
        logger.debug("Failed to extract TOC from %s: %s", pdf_path, e)
        return []

import logging
import re

from finreportparser.fusion.headers_footers import strip_header_footer_lines

logger = logging.getLogger(__name__)


def strip_broker_template_tags(text: str) -> str:
    if not text:
        return text

    text = re.sub(r"\[Table_[A-Za-z0-9_]+\]", "", text)
    text = re.sub(r"\\\[Table_[A-Za-z0-9_]+\\\]", "", text)

    return text.strip()


def strip_repeated_headers_footers(text: str, *, enabled: bool = True) -> str:
    """Legacy name — delegates to shared header/footer line stripper + table scrub.

    When *enabled* is False, text is returned unchanged so callers can keep
    page headers/footers when ``strip_headers_footers`` is off.
    """
    if not text or not enabled:
        return text

    lines = text.split("\n")
    cleaned_lines = []

    for line in lines:
        stripped = line.strip()

        if not stripped:
            cleaned_lines.append(line)
            continue

        if stripped.startswith("|") and stripped.endswith("|"):
            cells = stripped.split("|")
            inner = cells[1:-1]
            # Page-number residue rows look like ``| | | - 12 - | | |`` — mostly
            # empty cells with an isolated number. Real data rows (e.g. rating
            # scales ``| Weaker | 1 | 2 | … | Stronger |``) are dense, so numeric
            # cells there must be kept. Only scrub numeric cells in sparse rows.
            n_inner = len(inner)
            n_empty = sum(1 for c in inner if not c.strip())
            sparse_row = n_inner >= 3 and n_empty >= max(2, n_inner // 2)
            cleaned_cells = []
            for i, cell in enumerate(cells):
                if i == 0 or i == len(cells) - 1:
                    cleaned_cells.append(cell)
                    continue

                cell_stripped = cell.strip()

                if cell_stripped.startswith("请务必阅读正文之后"):
                    cleaned_cells.append(" " * len(cell))
                elif cell_stripped.startswith("免责声明和披露"):
                    cleaned_cells.append(" " * len(cell))
                elif cell_stripped == "证券研究报告":
                    cleaned_cells.append(" " * len(cell))
                elif sparse_row and re.match(r"^[-—\s]*\d{1,4}[-—\s]*$", cell_stripped):
                    cleaned_cells.append(" " * len(cell))
                else:
                    cleaned_cells.append(cell)

            cleaned_lines.append("|".join(cleaned_cells))
            continue

        cleaned_lines.append(line)

    joined = "\n".join(cleaned_lines)
    return strip_header_footer_lines(joined)


def _collapse_cjk_latin_spacing(text: str) -> str:
    """Light cleanup of ``年 5 月``-style digit/CJK spacing without breaking English."""
    if not text:
        return text
    # CJK + space + digit / digit + space + CJK (common PDF extraction artifact)
    text = re.sub(r"([\u4e00-\u9fff])\s+(\d)", r"\1\2", text)
    text = re.sub(r"(\d)\s+([\u4e00-\u9fff])", r"\1\2", text)
    # Collapse 3+ blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def dehyphenate_line_breaks(text: str) -> str:
    """Join words split by end-of-line hyphens (OCR / PDF line wrap)."""
    if not text:
        return text
    # classic soft hyphenation with optional \r and spaces: alpha- \r?\n \s* alpha → join
    text = re.sub(r"([A-Za-z\u4e00-\u9fff])-\s*\r?\n\s*([a-z\u4e00-\u9fff])", r"\1\2", text)
    # hyphen + spaces + lowercase continuation on same visual line after OCR
    text = re.sub(r"([A-Za-z])-\s{1,2}([a-z]{2,})", r"\1\2", text)
    return text


_CHECKBOX_LINE_RE = re.compile(r"^(?:√|□|☑|☐)\s*(?:适用|不适用)(?:\s+(?:√|□)\s*(?:适用|不适用))?")


def _split_semantic_lines(text: str) -> str:
    """Separate checkbox/heading runs that PDF merged into one text block.

    PDF blocks sometimes contain ``□适用 √不适用B.公司...√适用...正文`` in one
    string. Keep the body text, but insert paragraph boundaries at the generic
    UI/heading markers so Markdown is readable. No document-specific strings.
    """
    text = re.sub(
        r"(?<!\n)((?:√|□|☑|☐)\s*(?:适用|不适用)(?:\s+(?:√|□)\s*(?:适用|不适用))?)(?=\S)",
        r"\1\n\n",
        text,
    )
    text = re.sub(r"\n(?=(?:[A-Z]\.|\d+\.\s|[（(]\d+[）)]))", "\n\n", text)
    return text


def sanitize_document_text(text: str, *, strip_headers_footers: bool = True) -> str:
    """Clean residual noise in free text.

    *strip_headers_footers* controls whether header/footer pattern lines and
    broker stamp cells are removed. Other cleanups (template tags, OCR phrase
    fixes, CJK spacing) always run.
    """
    if not text:
        return text

    text = strip_broker_template_tags(text)
    text = dehyphenate_line_breaks(text)
    text = strip_repeated_headers_footers(text, enabled=strip_headers_footers)
    # Light OCR phrase cleanup for residual text blocks (tables go through
    # table_repair which applies the full lexicon + structural fixes).
    try:
        from finreportparser.fusion.table_repair import apply_ocr_phrase_fixes

        text = apply_ocr_phrase_fixes(text)
    except Exception as e:
        logger.debug("OCR phrase fix skipped: %s", e)

    text = _split_semantic_lines(text)
    text = _collapse_cjk_latin_spacing(text)
    return text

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


def strip_repeated_headers_footers(text: str) -> str:
    """Legacy name — delegates to shared header/footer line stripper + table scrub."""
    if not text:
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
            cleaned_cells = []
            for i, cell in enumerate(cells):
                if i == 0 or i == len(cells) - 1:
                    cleaned_cells.append(cell)
                    continue

                cell_stripped = cell.strip()

                if cell_stripped == "HAITONG":
                    cleaned_cells.append(" " * len(cell))
                elif cell_stripped == "海通证券":
                    cleaned_cells.append(" " * len(cell))
                elif cell_stripped in ["金融工程研究", "证券研究报告", "金融工程专题报告", "固收研究"]:
                    cleaned_cells.append(" " * len(cell))
                elif cell_stripped.startswith("请务必阅读正文之后"):
                    cleaned_cells.append(" " * len(cell))
                elif cell_stripped.startswith("免责声明和披露"):
                    cleaned_cells.append(" " * len(cell))
                elif re.match(r"^[-—\s]*\d+[-—\s]*$", cell_stripped):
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


def sanitize_document_text(text: str) -> str:
    if not text:
        return text

    text = strip_broker_template_tags(text)
    text = strip_repeated_headers_footers(text)
    # Light OCR phrase cleanup for residual text blocks (tables go through
    # table_repair which applies the full lexicon + structural fixes).
    try:
        from finreportparser.fusion.table_repair import apply_ocr_phrase_fixes

        text = apply_ocr_phrase_fixes(text)
    except Exception as e:
        logger.debug("OCR phrase fix skipped: %s", e)

    text = _collapse_cjk_latin_spacing(text)
    return text

import logging
import re

from finreportparser.types import BlockType, PageBlock, PageResult

logger = logging.getLogger(__name__)


def _get_table_columns(markdown: str) -> int:
    lines = markdown.strip().split("\n")
    if not lines:
        return 0
    return lines[0].count("|") - 1


def _get_table_header(markdown: str) -> str:
    lines = markdown.strip().split("\n")
    if not lines:
        return ""
    return lines[0]


def _normalize_header(header: str) -> str:
    header = header.replace("|", "")
    return re.sub(r"\s+", "", header)


def _pad_table_columns(table: str, target_cols: int) -> str:
    lines = table.strip().split("\n")
    padded_lines = []
    for i, line in enumerate(lines):
        if not line.strip():
            padded_lines.append(line)
            continue

        line = line.strip()
        if not line.startswith("|"):
            line = "| " + line
        if not line.endswith("|"):
            line = line + " |"

        current_cols = line.count("|") - 1

        if current_cols < target_cols:
            diff = target_cols - current_cols
            if i == 1 and set(line.replace("|", "").replace("-", "").replace(" ", "")) == set():
                padding = "---|" * diff
            else:
                padding = "   |" * diff

            padded_lines.append(line + padding)
        else:
            padded_lines.append(line)

    return "\n".join(padded_lines)


def _merge_markdown_tables(table1: str, table2: str) -> str:
    lines1 = table1.strip().split("\n")
    lines2 = table2.strip().split("\n")

    if len(lines2) > 2 and set(lines2[1].strip().replace("|", "").replace("-", "").replace(" ", "")) == set():
        lines2 = lines2[2:]
    elif len(lines2) > 1 and "|" in lines2[0]:
        lines2 = lines2[1:]

    return "\n".join(lines1 + lines2)


_CAPTION_RE = re.compile(r"^\s*(?:表|图|Table|Figure)\s*\d+", re.I)
_HEADER_KEYWORDS = (
    "项目",
    "指标",
    "年度",
    "季度",
    "名称",
    "类别",
    "时间",
    "年份",
    "单位",
    "代码",
    "简称",
    "科目",
)
_NUMERIC_CELL_RE = re.compile(r"^\(?-?[\d,]+(?:\.\d+)?%?\)?$")


def _is_separator_row(line: str) -> bool:
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    return bool(cells) and all(re.fullmatch(r":?-+:?", c or "") for c in cells)


def _looks_like_data_row(header: str) -> bool:
    cells = [c.strip() for c in header.strip().strip("|").split("|")]
    joined = "".join(cells)
    if any(keyword in joined for keyword in _HEADER_KEYWORDS):
        return False
    numeric = sum(1 for cell in cells if _NUMERIC_CELL_RE.match(cell))
    return numeric >= 1


def _table_at_page_top(page: PageResult, block: PageBlock) -> bool:
    if block.bbox is None:
        return False
    height = page.height or 842.0
    return block.bbox.y0 <= height * 0.2


def _table_at_page_bottom(page: PageResult, block: PageBlock) -> bool:
    if block.bbox is None:
        return False
    height = page.height or 842.0
    return block.bbox.y1 >= height * 0.6


def _merge_continuation_tables(table1: str, table2: str) -> str:
    """Append a headerless continuation table, keeping its first data row."""
    lines1 = table1.strip().split("\n")
    lines2 = table2.strip().split("\n")
    while lines2 and _is_separator_row(lines2[0]):
        lines2 = lines2[1:]
    if len(lines2) >= 2 and _is_separator_row(lines2[1]):
        lines2 = [lines2[0], *lines2[2:]]
    return "\n".join(lines1 + lines2)


def _has_new_table_caption_above(page: PageResult, tbl_idx: int, *, max_gap: float = 90.0) -> bool:
    """True when a numbered table/figure caption introduces this table.

    A same header on the next page is not enough evidence of continuation: a
    new table can reuse the exact header (e.g. 表24/表25 for different periods).
    A fresh caption immediately above the table blocks the merge. Continuation
    captions containing 续 / continued are allowed through.
    """
    table_bbox = page.blocks[tbl_idx].bbox
    for block in page.blocks[:tbl_idx]:
        if block.type != BlockType.TEXT:
            continue
        text = (block.text or "").strip()
        if not text or not _CAPTION_RE.match(text):
            continue
        if "续" in text or "continued" in text.lower():
            continue
        if table_bbox is None or block.bbox is None:
            return True
        if block.bbox.y1 <= table_bbox.y0 + 5 and table_bbox.y0 - block.bbox.y1 <= max_gap:
            return True
    return False


def _is_continuation_stub(block: PageBlock) -> bool:
    meta = block.metadata or {}
    return bool(meta.get("continued_table"))


def _last_table_index(blocks: list[PageBlock]) -> int | None:
    for idx in range(len(blocks) - 1, -1, -1):
        b = blocks[idx]
        if b.type == BlockType.TABLE and b.text and not _is_continuation_stub(b):
            return idx
    return None


def _first_table_index(blocks: list[PageBlock]) -> int | None:
    for idx, b in enumerate(blocks):
        if b.type == BlockType.TABLE and b.text and not _is_continuation_stub(b):
            return idx
    return None


def _ensure_continuation_stub(page: PageResult, into_page: int) -> None:
    """Keep a page-level pointer after its table was absorbed into *into_page*."""
    # Drop prior stubs so we do not stack them
    page.blocks = [b for b in page.blocks if not _is_continuation_stub(b)]
    if any(b.text for b in page.blocks):
        return
    page.blocks.insert(
        0,
        PageBlock(
            type=BlockType.TEXT,
            text=f"（续表，已合并至第{into_page}页）",
            metadata={
                "continued_table": True,
                "merged_into_page": into_page,
            },
        ),
    )


def merge_continued_tables(pages: list[PageResult]) -> list[PageResult]:
    if not pages:
        return pages

    merged_any = True
    while merged_any:
        merged_any = False

        for i in range(len(pages)):
            current_page = pages[i]
            if not current_page.blocks:
                continue

            last_tbl_idx = _last_table_index(current_page.blocks)
            if last_tbl_idx is None:
                continue

            next_page_idx = -1
            next_tbl_idx = None
            for j in range(i + 1, len(pages)):
                # Skip pure-stub continuation pages when chaining multi-page tables
                tbl_idx = _first_table_index(pages[j].blocks)
                if tbl_idx is not None:
                    next_page_idx = j
                    next_tbl_idx = tbl_idx
                    break

            if next_page_idx == -1 or next_tbl_idx is None:
                continue

            next_page = pages[next_page_idx]
            last_block = current_page.blocks[last_tbl_idx]
            first_block = next_page.blocks[next_tbl_idx]

            if _has_new_table_caption_above(next_page, next_tbl_idx):
                continue

            if last_block.type == BlockType.TABLE and first_block.type == BlockType.TABLE:
                if last_block.text and first_block.text:
                    cols1 = _get_table_columns(last_block.text)
                    cols2 = _get_table_columns(first_block.text)

                    header1 = _get_table_header(last_block.text)
                    header2 = _get_table_header(first_block.text)

                    norm_header1 = _normalize_header(header1)
                    norm_header2 = _normalize_header(header2)

                    same_header = norm_header1 == norm_header2
                    continuation = (
                        not same_header
                        and cols1 == cols2
                        and _looks_like_data_row(header2)
                        and _table_at_page_bottom(current_page, last_block)
                        and _table_at_page_top(next_page, first_block)
                    )
                    if same_header or continuation:
                        if same_header and cols1 != cols2:
                            logger.warning(
                                f"Column count mismatch between tables on page {current_page.page_num} "
                                f"({cols1} cols) and {next_page.page_num} ({cols2} cols). Attempting reconciliation."
                            )
                            target_cols = max(cols1, cols2)
                            if cols1 < target_cols:
                                last_block.text = _pad_table_columns(last_block.text, target_cols)
                                cols1 = target_cols
                            if cols2 < target_cols:
                                first_block.text = _pad_table_columns(first_block.text, target_cols)
                                cols2 = target_cols

                        if cols1 > 0:
                            if continuation:
                                merged_text = _merge_continuation_tables(last_block.text, first_block.text)
                            else:
                                merged_text = _merge_markdown_tables(last_block.text, first_block.text)

                            last_block.text = merged_text
                            if not last_block.metadata:
                                last_block.metadata = {}

                            source_pages = last_block.metadata.get("source_pages", [current_page.page_num])
                            if first_block.metadata:
                                next_source_pages = first_block.metadata.get("source_pages", [next_page.page_num])
                            else:
                                next_source_pages = [next_page.page_num]
                            for p in next_source_pages:
                                if p not in source_pages:
                                    source_pages.append(p)
                            last_block.metadata["source_pages"] = source_pages

                            next_page.blocks.pop(next_tbl_idx)
                            _ensure_continuation_stub(next_page, current_page.page_num)
                            merged_any = True
                            break

    return pages

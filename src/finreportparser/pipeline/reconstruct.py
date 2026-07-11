"""Reading-order reconstruction for page blocks.

Merges text/OCR/table/image placeholders by y/x reading order.
Sorting key: (round(y0/10)*10, x0) for multi-column basic support.
"""

from typing import List, Optional

from finreportparser.types import PageBlock, PageResult


def sort_blocks_reading_order(blocks: List[PageBlock]) -> List[PageBlock]:
    """Sort blocks by (rounded_y_band, x0) reading order.

    Blocks without a bbox are placed at the end, preserving their
    relative order (stable sort).
    """
    with_bbox = [b for b in blocks if b.bbox is not None]
    without_bbox = [b for b in blocks if b.bbox is None]

    with_bbox.sort(
        key=lambda b: (round(b.bbox.y0 / 10) * 10, b.bbox.x0)
    )

    return with_bbox + without_bbox


def merge_page_content(
    text_blocks: List[PageBlock],
    ocr_blocks: Optional[List[PageBlock]] = None,
    table_blocks: Optional[List[PageBlock]] = None,
    image_placeholders: Optional[List[PageBlock]] = None,
    needs_ocr: bool = False,
) -> List[PageBlock]:
    """Merge text/OCR/table/image blocks into a single reading-order list.

    Policy:
    - If ocr_blocks non-empty and (no text_blocks OR needs_ocr):
      use ocr_blocks + tables + images, sorted.
    - Else: text_blocks + tables + images, sorted by bbox.
    """
    ocr_blocks = ocr_blocks or []
    table_blocks = table_blocks or []
    image_placeholders = image_placeholders or []

    if ocr_blocks and (not text_blocks or needs_ocr):
        merged = list(ocr_blocks) + list(table_blocks) + list(image_placeholders)
    else:
        merged = list(text_blocks) + list(table_blocks) + list(image_placeholders)

    return sort_blocks_reading_order(merged)


def reconstruct_document_pages(pages: List[PageResult]) -> List[PageResult]:
    """Re-sort blocks within each page by reading order.

    Returns new PageResult objects with sorted blocks; does not mutate input.
    """
    result: List[PageResult] = []
    for page in pages:
        sorted_blocks = sort_blocks_reading_order(page.blocks)
        result.append(
            PageResult(
                page_num=page.page_num,
                blocks=sorted_blocks,
                classification=page.classification,
                needs_ocr=page.needs_ocr,
                width=page.width,
                height=page.height,
            )
        )
    return result
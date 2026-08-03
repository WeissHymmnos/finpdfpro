"""Flat reading-order content list — inspired by MinerU ``content_list.json``.

A simplified intermediate representation: one dict per block in reading order,
ready for RAG chunking or secondary tools. Does not replace full DocumentResult.
"""

from __future__ import annotations

from typing import Any

from finreportparser.types import DocumentResult, PageBlock


def block_to_content_item(block: PageBlock, *, page_num: int, index: int) -> dict[str, Any]:
    item: dict[str, Any] = {
        "type": str(block.type),
        "page": page_num,
        "index": index,
        "text": block.text or "",
    }
    if block.bbox is not None:
        item["bbox"] = [block.bbox.x0, block.bbox.y0, block.bbox.x1, block.bbox.y1]
    if block.confidence is not None:
        item["confidence"] = block.confidence
    if block.metadata:
        # Keep small metadata keys useful for downstream
        for k in ("reading_order", "table_source", "table_score", "chart_meta"):
            if k in block.metadata:
                item[k] = block.metadata[k]
    return item


def document_to_content_list(doc: DocumentResult) -> list[dict[str, Any]]:
    """Flatten all page blocks in page order (blocks already reading-ordered)."""
    items: list[dict[str, Any]] = []
    global_i = 0
    for page in doc.pages:
        for block in page.blocks:
            if not (block.text or "").strip() and block.type not in ("image", "chart"):
                continue
            items.append(block_to_content_item(block, page_num=page.page_num, index=global_i))
            global_i += 1
    return items


def content_list_to_markdown(items: list[dict[str, Any]]) -> str:
    """Minimal MD from content_list (no frontmatter)."""
    parts: list[str] = []
    cur_page = None
    for it in items:
        p = it.get("page")
        if p != cur_page:
            cur_page = p
            parts.append(f"\n<!-- page: {p} -->\n")
        t = it.get("type")
        text = (it.get("text") or "").strip()
        if not text:
            continue
        if t == "table":
            parts.append(text + "\n")
        elif t == "formula":
            parts.append(f"$$\n{text}\n$$\n")
        else:
            parts.append(text + "\n")
    return "\n".join(parts).strip() + ("\n" if parts else "")

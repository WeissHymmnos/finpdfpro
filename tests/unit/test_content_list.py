"""MinerU-style content_list intermediate format."""

from finreportparser.pipeline.content_list import document_to_content_list
from finreportparser.types import (
    BlockType,
    DocumentMetadata,
    DocumentResult,
    PageBlock,
    PageResult,
    QualityMode,
)


def test_document_to_content_list_order():
    doc = DocumentResult(
        metadata=DocumentMetadata(source="t.pdf", mode=QualityMode.FAST),
        pages=[
            PageResult(
                page_num=1,
                blocks=[
                    PageBlock(type=BlockType.TEXT, text="标题"),
                    PageBlock(type=BlockType.TABLE, text="| a | b |"),
                ],
            ),
            PageResult(
                page_num=2,
                blocks=[PageBlock(type=BlockType.TEXT, text="第二页")],
            ),
        ],
    )
    items = document_to_content_list(doc)
    assert len(items) == 3
    assert items[0]["text"] == "标题"
    assert items[0]["page"] == 1
    assert items[0]["type"] == "text"
    assert items[1]["type"] == "table"
    assert items[2]["page"] == 2

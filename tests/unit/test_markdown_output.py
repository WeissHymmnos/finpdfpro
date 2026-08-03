"""Markdown renderer unit tests."""

from finreportparser.output.markdown import render_markdown
from finreportparser.types import (
    BlockType,
    DocumentMetadata,
    DocumentResult,
    PageBlock,
    PageResult,
    QualityMode,
    TocEntry,
)


def _doc(blocks: list[PageBlock], *, toc=None) -> DocumentResult:
    return DocumentResult(
        metadata=DocumentMetadata(title="T", source="s.pdf", mode=QualityMode.BALANCED),
        pages=[PageResult(page_num=1, blocks=blocks)],
        toc=toc or [],
    )


def test_render_text_and_table():
    md = render_markdown(
        _doc(
            [
                PageBlock(type=BlockType.TEXT, text="归母净利润 12.3 亿元"),
                PageBlock(type=BlockType.TABLE, text="| a | b |\n|---|---|\n| 1 | 2 |"),
            ]
        )
    )
    assert "归母净利润" in md
    assert "| a | b |" in md
    assert "page: 1" in md


def test_render_skips_header_footer():
    md = render_markdown(
        _doc(
            [
                PageBlock(type=BlockType.HEADER, text="固收研究"),
                PageBlock(type=BlockType.FOOTER, text="第1页"),
                PageBlock(type=BlockType.TEXT, text="正文内容"),
            ]
        )
    )
    assert "固收研究" not in md
    assert "正文内容" in md


def test_render_keeps_header_footer_when_disabled():
    md = render_markdown(
        _doc(
            [
                PageBlock(type=BlockType.HEADER, text="固收研究"),
                PageBlock(type=BlockType.FOOTER, text="第1页 共10页"),
                PageBlock(type=BlockType.TEXT, text="正文内容"),
            ]
        ),
        strip_headers_footers=False,
    )
    assert "固收研究" in md
    assert "第1页" in md
    assert "正文内容" in md


def test_render_formula_block():
    md = render_markdown(_doc([PageBlock(type=BlockType.FORMULA, text="ES_i = \\sum w_i")]))
    assert "$$" in md
    assert "ES_i" in md


def test_render_chart_block():
    md = render_markdown(
        _doc(
            [
                PageBlock(
                    type=BlockType.CHART,
                    text="柱状图描述",
                    metadata={
                        "chart_meta": {
                            "chart_type": "bar",
                            "title": "营收",
                            "classification": {"confidence": 0.9, "source": "ocr"},
                        }
                    },
                )
            ]
        )
    )
    assert "图表" in md or "营收" in md
    assert "柱状图描述" in md


def test_render_toc():
    md = render_markdown(
        _doc(
            [PageBlock(type=BlockType.TEXT, text="body")],
            toc=[TocEntry(level=1, title="第一章", page=1)],
        )
    )
    assert "目录" in md
    assert "第一章" in md

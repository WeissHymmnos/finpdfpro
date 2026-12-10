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


def test_render_table_no_exact_dup_percents_after_sanitize():
    """Production path: TABLE → repair → sanitize → dualize (render_markdown).

    Skeptic regression: dualize-then-sanitize + apply_ocr_phrase_fixes
    ``\\b(\\d),(\\d{2})\\b`` turned locale duals into exact dups.
    """
    import re

    from finreportparser.fusion.sanitize import sanitize_document_text
    from finreportparser.fusion.table_repair import dualize_decimal_cells
    from finreportparser.output import write_document

    gfm = "| name | ret |\n| --- | --- |\n| 宁波东力 | 6.50% |\n| other | 0.32% |\n"
    doc = _doc([PageBlock(type=BlockType.TABLE, text=gfm)])
    md = render_markdown(doc)
    # Must not contain exact-duplicate percent tokens in any cell
    assert not re.search(r"(\d+\.\d+%)\s+\1", md), md
    assert "6.50%" in md
    assert "| 宁波东力 | 6.50% 6.50% |" not in md
    assert "| other | 0.32% 0.32% |" not in md
    # Defense layers: phrase-fix preserves duals; dualize-after-sanitize recovers
    dual = dualize_decimal_cells(gfm)
    assert "6,50%" in dual
    assert "6.50% 6.50%" not in sanitize_document_text(dual)
    # write_document uses the same render path
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as td:
        md_path, _json_path = write_document(doc, out_dir=Path(td), stem="t")
        written = md_path.read_text(encoding="utf-8")
        assert not re.search(r"(\d+\.\d+%)\s+\1", written), written


def test_render_table_collapses_preexisting_exact_dup_percents():
    """Text-layer exact dups collapse on the real render path."""
    import re

    gfm = "| name | ret |\n| --- | --- |\n| x | 0.32% 0.32% |\n"
    md = render_markdown(_doc([PageBlock(type=BlockType.TABLE, text=gfm)]))
    assert "0.32%" in md
    assert not re.search(r"(0\.32%)\s+\1", md), md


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


def test_wrap_math_spans_does_not_reorder_prose_tokens():
    from finreportparser.fusion.math_unicode import wrap_math_spans

    src = "First sentence remains first.\nSecond sentence remains second."
    out = wrap_math_spans(src)
    assert out.index("First") < out.index("Second")
    assert "First sentence remains first." in out
    assert "Second sentence remains second." in out
    # Prose ending with a hyphen must not glue onto the next paragraph.
    glued = wrap_math_spans("risk-\nparity strategy in FOF")
    assert "parity" in glued
    assert glued.index("risk") < glued.index("parity")


def test_wrap_math_spans_whole_equation_and_acronyms():
    """Whole equations are wrapped once; finance acronyms are not subscripts."""
    from finreportparser.fusion.math_unicode import wrap_math_spans

    # Previously produced a half-wrapped "$f(x) =$ ax + b".
    assert wrap_math_spans("f(x) = ax + b") == "$f(x) = ax + b$"
    assert wrap_math_spans("1+1=2") == "$1+1=2$"
    # Previously turned the TTM acronym into (T_{T_M}).
    assert wrap_math_spans("PE (TTM) = 12.3x") == "$PE (TTM) = 12.3x$"


def test_wrap_math_spans_keeps_cjk_and_punctuation():
    """CJK labels stay plain text; trailing punctuation stays outside math."""
    from finreportparser.fusion.math_unicode import wrap_math_spans

    cjk = "市盈率(TTM) = 12.3x"
    assert wrap_math_spans(cjk) == cjk
    wrapped = wrap_math_spans("Beta = 1.2, Alpha = 3.4%")
    assert "$= 1.2$," in wrapped


def test_wrap_math_spans_joins_multiline_equation():
    from finreportparser.fusion.math_unicode import wrap_math_spans

    out = wrap_math_spans("d(X1, X2) +\nd(X2, X1) = 1")
    assert out == "$d(X_1, X_2) + d(X_2, X_1) = 1$"


def test_wrap_math_spans_keeps_mixed_case_finance_acronyms():
    """VaR/CVaR/YoY must not be split into bogus subscripts (V_{a_R})."""
    from finreportparser.fusion.math_unicode import wrap_math_spans

    assert wrap_math_spans("VaR = 1.2") == "$VaR = 1.2$"
    assert wrap_math_spans("CVaR = 2.3") == "$CVaR = 2.3$"
    assert "V_{a_R}" not in wrap_math_spans("VaR = 1.2")
    assert wrap_math_spans("10.5 YoY") == "10.5 YoY"

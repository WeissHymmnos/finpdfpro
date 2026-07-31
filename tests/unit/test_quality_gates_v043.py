"""Quality gates: author-card reject, TOC junk, glued factor header repair."""

from finreportparser.extract.toc import is_junk_toc_title
from finreportparser.fusion.table_quality import is_acceptable_table, score_table
from finreportparser.fusion.table_repair import repair_table_gfm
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


def test_reject_author_card_table():
    gfm = """|  | SAC No. S0570518110002 | zhang@htsc.com |
| --- | --- | --- |
| 核心观点 | SFC No. AMB145 | +(86) 10 6321 1166 |
| 理论上，转债品种的定价受股、债等多重因素影响，天然更适合用因子模型 | 研究员 | yinchao@htsc.com |
| 进行分解及表达，再加上AI大模型的加持，转债量化的效率可能更高。 | 方翔宇 | fang@htsc.com |
"""
    assert score_table(gfm) == 0.0
    assert not is_acceptable_table(gfm)


def test_repair_glued_factor_header_and_numbers():
    bad = """| 展示名称 | 中性化处理 |  | 年化收益率 | 年化波动率 最大回撤 | 夏普比率 因子IC | RankIC | 超额收益 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| YTM | 评级、期限、规模 | 14.17% | 11.99% | -9.16% | 1.17 7.24% | 10.11% | 6.90% |
| 纯债溢价率因子 | 评级、期限、规模 | 14.98% | 12.82% | -13.87% | 1.16 8.08% | 12.83% | 7.88% |
"""
    r = repair_table_gfm(bad)
    assert r.repaired
    assert "年化波动率" in r.gfm and "最大回撤" in r.gfm
    assert "夏普比率" in r.gfm and "因子IC" in r.gfm
    # Numbers should be split into own cells
    assert "| 1.17 |" in r.gfm or "| 1.17 |" in r.gfm.replace("  ", " ")
    assert is_acceptable_table(r.gfm)
    assert score_table(r.gfm) > score_table(bad)


def test_render_drops_junk_toc_and_author_card():
    doc = DocumentResult(
        metadata=DocumentMetadata(title="t", source="x.pdf", mode=QualityMode.BALANCED),
        pages=[
            PageResult(
                page_num=1,
                blocks=[
                    PageBlock(
                        type=BlockType.TABLE,
                        text=(
                            "|  | SAC No. S057 | a@htsc.com |\n"
                            "| --- | --- | --- |\n"
                            "| 核心观点 | 研究员 | 长文本" + ("字" * 40) + " |\n"
                        ),
                    ),
                    PageBlock(type=BlockType.TEXT, text="正文开始"),
                ],
            )
        ],
        toc=[
            TocEntry(level=1, title="OLE_LINK6", page=1),
            TocEntry(level=1, title="docStart", page=1),
            TocEntry(level=1, title="前言", page=2),
            TocEntry(level=1, title="单因子篇", page=8),
        ],
    )
    md = render_markdown(doc)
    assert "OLE_LINK" not in md
    assert "docStart" not in md
    assert "前言" in md and "单因子篇" in md
    assert "SAC No" not in md  # author card table dropped
    assert "正文开始" in md


def test_junk_toc_helpers():
    assert is_junk_toc_title("OLE_LINK1")
    assert not is_junk_toc_title("正文目录")

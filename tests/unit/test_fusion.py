import pytest

from finreportparser.fusion.metrics import extract_metrics, extract_metrics_from_table, metrics_to_markdown_table
from finreportparser.fusion.quality import run_quality_checks
from finreportparser.fusion.rules_numbers import check_table_sum_consistency, parse_numbers
from finreportparser.fusion.tables_cross_page import merge_continued_tables
from finreportparser.fusion.terms import canonicalize
from finreportparser.types import (
    BBox,
    BlockType,
    DocumentMetadata,
    DocumentResult,
    PageBlock,
    PageResult,
    QualityMode,
)


def test_parse_numbers():
    text = "营收 12.3亿元，毛利率 45.2%，增长 10.5 YoY，下降 -5.0 QoQ，成本 100万，单价 50元"
    numbers = parse_numbers(text)

    assert len(numbers) == 6

    assert numbers[0].value == 12.3
    assert numbers[0].unit == "亿元"

    assert numbers[1].value == 45.2
    assert numbers[1].unit == "%"

    assert numbers[2].value == 10.5
    assert numbers[2].unit == "YoY"

    assert numbers[3].value == -5.0
    assert numbers[3].unit == "QoQ"

    assert numbers[4].value == 100.0
    assert numbers[4].unit == "万"

    assert numbers[5].value == 50.0
    assert numbers[5].unit == "元"


def test_check_table_sum_consistency():
    assert check_table_sum_consistency([10.0, 20.0, 30.0], 60.0)
    assert check_table_sum_consistency([10.0, 20.0, 30.0], 60.005)
    assert not check_table_sum_consistency([10.0, 20.0, 30.0], 61.0)


def test_canonicalize():
    assert canonicalize("归属于母公司股东的净利润") == "归母净利润"
    assert canonicalize("销售毛利率") == "毛利率"
    assert canonicalize("未知指标") == "未知指标"


@pytest.mark.parametrize(
    "alias,canonical",
    [
        ("营业收入", "营收"),
        ("主营业务收入", "营收"),
        ("主营业务成本", "营业成本"),
        ("总营业收入", "营业总收入"),
        ("总营业成本", "营业总成本"),
        ("营业毛利", "毛利"),
        ("销售毛利率", "毛利率"),
        ("营业毛利率", "毛利率"),
        ("销售净利率", "净利率"),
        ("营业净利率", "净利率"),
        ("营业利润额", "营业利润"),
        ("税前利润", "利润总额"),
        ("税后利润", "净利润"),
        ("归属于母公司股东的净利润", "归母净利润"),
        ("归属于上市公司股东的净利润", "归母净利润"),
        ("归属于母公司所有者的净利润", "归母净利润"),
        ("扣除非经常性损益后的净利润", "扣非净利润"),
        ("归属于上市公司股东的扣除非经常性损益的净利润", "扣非净利润"),
        ("归属于上市公司股东的扣除非经常性损益后的净利润", "扣非净利润"),
        ("EBIT", "息税前利润"),
        ("EBITDA", "息税折旧摊销前利润"),
        ("资产总额", "总资产"),
        ("资产总计", "总资产"),
        ("负债总额", "总负债"),
        ("负债总计", "总负债"),
        ("所有者权益合计", "净资产"),
        ("股东权益合计", "净资产"),
        ("归属于母公司所有者权益合计", "归母净资产"),
        ("归属于母公司股东权益合计", "归母净资产"),
        ("银行存款及现金", "货币资金"),
        ("应收账款净额", "应收账款"),
        ("存货净额", "存货"),
        ("固定资产净额", "固定资产"),
        ("无形资产净额", "无形资产"),
        ("商誉净额", "商誉"),
        ("短期贷款", "短期借款"),
        ("长期贷款", "长期借款"),
        ("应付账款总额", "应付账款"),
        ("经营活动产生的现金流量净额", "经营活动现金流"),
        ("经营活动现金流量净额", "经营活动现金流"),
        ("投资活动产生的现金流量净额", "投资活动现金流"),
        ("投资活动现金流量净额", "投资活动现金流"),
        ("筹资活动产生的现金流量净额", "筹资活动现金流"),
        ("筹资活动现金流量净额", "筹资活动现金流"),
        ("现金及现金等价物净增加额", "现金净增加额"),
        ("期末现金及现金等价物余额", "期末现金余额"),
        ("FCF", "自由现金流"),
        ("营业费用", "销售费用"),
        ("行政管理费用", "管理费用"),
        ("研发支出", "研发费用"),
        ("研究开发费用", "研发费用"),
        ("利息支出及手续费", "财务费用"),
        ("三费合计", "期间费用"),
        ("净资产收益率", "ROE"),
        ("加权平均净资产收益率", "ROE"),
        ("全面摊薄净资产收益率", "ROE"),
        ("总资产收益率", "ROA"),
        ("总资产报酬率", "ROA"),
        ("负债比率", "资产负债率"),
        ("流动资产/流动负债", "流动比率"),
        ("速动资产/流动负债", "速动比率"),
        ("负债权益比率", "产权比率"),
        ("存货周转次数", "存货周转率"),
        ("应收账款周转次数", "应收账款周转率"),
        ("总资产周转次数", "总资产周转率"),
        ("每股收益", "EPS"),
        ("基本每股收益", "EPS"),
        ("稀释每股收益", "EPS"),
        ("每股净资产", "BPS"),
        ("市盈率", "PE"),
        ("滚动市盈率", "PE_TTM"),
        ("市盈率(TTM)", "PE_TTM"),
        ("市盈率（TTM）", "PE_TTM"),
        ("市净率", "PB"),
        ("市销率", "PS"),
        ("企业价值/息税折旧摊销前利润", "EV_EBITDA"),
    ],
)
def test_canonicalize_parametrized(alias, canonical):
    assert canonicalize(alias) == canonical


def test_glossary_size():
    from finreportparser.fusion.terms import GLOSSARY

    assert len(GLOSSARY) >= 50
    distinct_canonicals = set(GLOSSARY.values())
    assert len(distinct_canonicals) >= 50


def test_extract_metrics():
    text = (
        "本期营业收入 12.3亿元，同比增长 10.5 YoY。归属于母公司股东的净利润 4.5亿元，环比 2.0 QoQ。销售毛利率 45.2%。"
    )
    metrics = extract_metrics(text, page_num=1)

    assert len(metrics) == 3

    assert metrics[0].name == "营收"
    assert metrics[0].value == 12.3
    assert metrics[0].unit == "亿元"
    assert metrics[0].yoy == 10.5
    assert metrics[0].page_num == 1

    assert metrics[1].name == "归母净利润"
    assert metrics[1].value == 4.5
    assert metrics[1].unit == "亿元"
    assert metrics[1].qoq == 2.0

    assert metrics[2].name == "毛利率"
    assert metrics[2].value == 45.2
    assert metrics[2].unit == "%"


def test_extract_metrics_year_prefix():
    text = "2025年：营业收入100.0亿元，2024年营业收入90.0亿元，营业收入：2023年：80.0亿元"
    metrics = extract_metrics(text, page_num=1)

    assert len(metrics) == 3

    assert metrics[0].name == "营收"
    assert metrics[0].value == 100.0
    assert metrics[0].unit == "亿元"
    assert metrics[0].raw_value == "2025年：营业收入100.0亿元"

    assert metrics[1].name == "营收"
    assert metrics[1].value == 90.0
    assert metrics[1].unit == "亿元"
    assert metrics[1].raw_value == "2024年营业收入90.0亿元"

    assert metrics[2].name == "营收"
    assert metrics[2].value == 80.0
    assert metrics[2].unit == "亿元"
    assert metrics[2].raw_value == "营业收入：2023年：80.0亿元"


def test_extract_metrics_from_table():
    table = "| 营业收入 | 100.0亿元 | 80.0亿元 |"
    metrics = extract_metrics_from_table(table)
    assert len(metrics) >= 2
    assert metrics[0].name == "营收"
    assert metrics[0].value == 100.0
    assert metrics[1].name == "营收"
    assert metrics[1].value == 80.0


def test_extract_metrics_from_table_with_header():
    table = "| 指标 | 2025年 | 2024年 |\n|---|---|---|\n| 营业收入 | 100.0亿元 | 80.0亿元 |"
    metrics = extract_metrics_from_table(table)
    assert len(metrics) >= 2
    assert metrics[0].name == "营收"
    assert metrics[0].value == 100.0
    assert metrics[1].name == "营收"
    assert metrics[1].value == 80.0


def test_metrics_to_markdown_table():
    text = "营业收入 12.3亿元"
    metrics = extract_metrics(text, page_num=1)
    md = metrics_to_markdown_table(metrics)
    assert "| 营收 | 12.3 | 亿元 | - | - | 1 |" in md


def _assert_continuation_stub(page: PageResult, *, into_page: int) -> None:
    """Continuation pages keep a text stub after table merge (not empty)."""
    assert len(page.blocks) == 1
    stub = page.blocks[0]
    assert stub.type == BlockType.TEXT
    assert stub.metadata and stub.metadata.get("continued_table") is True
    assert stub.metadata.get("merged_into_page") == into_page
    assert "续表" in (stub.text or "")


def test_merge_continued_tables():
    table1 = "| A | B |\n|---|---|\n| 1 | 2 |"
    table2 = "| A | B |\n|---|---|\n| 3 | 4 |"

    pages = [
        PageResult(page_num=1, blocks=[PageBlock(type=BlockType.TABLE, text=table1)]),
        PageResult(page_num=2, blocks=[PageBlock(type=BlockType.TABLE, text=table2)]),
    ]

    merged_pages = merge_continued_tables(pages)

    assert len(merged_pages) == 2
    assert len(merged_pages[0].blocks) == 1
    _assert_continuation_stub(merged_pages[1], into_page=1)

    merged_text = merged_pages[0].blocks[0].text
    assert "1 | 2" in merged_text
    assert "3 | 4" in merged_text
    assert merged_text.count("| A | B |") == 1

    assert merged_pages[0].blocks[0].metadata["source_pages"] == [1, 2]


def test_merge_continued_tables_without_repeated_header():
    table1 = "| 项目 | 2023 | 2022 |\n|---|---|---|\n| 营业收入 | 100 | 90 |"
    table2 = "| 经营活动现金流 | 30 | 20 |\n|---|---|---|\n| 每股收益 | 1.2 | 1.1 |"

    pages = [
        PageResult(
            page_num=1,
            height=842,
            blocks=[PageBlock(type=BlockType.TABLE, text=table1, bbox=BBox(x0=50, y0=50, x1=550, y1=780))],
        ),
        PageResult(
            page_num=2,
            height=842,
            blocks=[PageBlock(type=BlockType.TABLE, text=table2, bbox=BBox(x0=50, y0=60, x1=550, y1=200))],
        ),
    ]

    merged_pages = merge_continued_tables(pages)

    assert len(merged_pages) == 2
    _assert_continuation_stub(merged_pages[1], into_page=1)
    merged_text = merged_pages[0].blocks[0].text
    assert "营业收入" in merged_text
    assert "经营活动现金流" in merged_text
    assert "每股收益" in merged_text
    assert merged_text.count("|---|---|---|") == 1


def test_run_quality_checks():
    doc = DocumentResult(
        metadata=DocumentMetadata(source="test", mode=QualityMode.FAST),
        pages=[
            PageResult(
                page_num=1,
                blocks=[
                    PageBlock(type=BlockType.TEXT, text="test", confidence=0.5),
                    PageBlock(type=BlockType.TEXT, text="test2", confidence=0.9),
                ],
            )
        ],
        metrics=[],
        mermaid=[],
    )

    quality = run_quality_checks(doc)

    assert quality["low_conf_count"] == 1
    assert quality["mermaid_invalid_count"] == 0
    assert quality["metrics_count"] == 0
    assert doc.quality == quality


def test_run_quality_checks_table_sum():
    table_text = (
        "| 项目 | 2021年 | 2022年 |\n"
        "|---|---|---|\n"
        "| 营业收入 | 100.00 | 200.00 |\n"
        "| 营业成本 | 80.00 | 150.00 |\n"
        "| 合计 | 180.00 | 360.00 |\n"
    )
    doc = DocumentResult(
        metadata=DocumentMetadata(source="test", mode=QualityMode.FAST),
        pages=[PageResult(page_num=1, blocks=[PageBlock(type=BlockType.TABLE, text=table_text)])],
        metrics=[],
        mermaid=[],
    )

    quality = run_quality_checks(doc)

    assert "table_sum_warnings" in quality
    warnings = quality["table_sum_warnings"]
    assert len(warnings) == 1
    assert warnings[0]["column_header"] == "2022年"
    assert warnings[0]["expected_total"] == 350.0
    assert warnings[0]["actual_total"] == 360.0
    assert warnings[0]["page_num"] == 1


def test_merge_whitespace_only_header_diff():
    table1 = "| A | B |\n|---|---|\n| 1 | 2 |"
    table2 = "|  A|B  |\n|---|---|\n| 3 | 4 |"

    pages = [
        PageResult(page_num=1, blocks=[PageBlock(type=BlockType.TABLE, text=table1)]),
        PageResult(page_num=2, blocks=[PageBlock(type=BlockType.TABLE, text=table2)]),
    ]

    merged_pages = merge_continued_tables(pages)

    assert len(merged_pages) == 2
    assert len(merged_pages[0].blocks) == 1
    _assert_continuation_stub(merged_pages[1], into_page=1)

    merged_text = merged_pages[0].blocks[0].text
    assert "1 | 2" in merged_text
    assert "3 | 4" in merged_text


def test_merge_3_page_chain():
    table1 = "| A | B |\n|---|---|\n| 1 | 2 |"
    table2 = "| A | B |\n|---|---|\n| 3 | 4 |"
    table3 = "| A | B |\n|---|---|\n| 5 | 6 |"

    pages = [
        PageResult(page_num=1, blocks=[PageBlock(type=BlockType.TABLE, text=table1)]),
        PageResult(page_num=2, blocks=[PageBlock(type=BlockType.TABLE, text=table2)]),
        PageResult(page_num=3, blocks=[PageBlock(type=BlockType.TABLE, text=table3)]),
    ]

    merged_pages = merge_continued_tables(pages)

    assert len(merged_pages) == 3
    assert len(merged_pages[0].blocks) == 1
    _assert_continuation_stub(merged_pages[1], into_page=1)
    _assert_continuation_stub(merged_pages[2], into_page=1)

    merged_text = merged_pages[0].blocks[0].text
    assert "1 | 2" in merged_text
    assert "3 | 4" in merged_text
    assert "5 | 6" in merged_text
    assert merged_pages[0].blocks[0].metadata["source_pages"] == [1, 2, 3]


def test_merge_col_mismatch(caplog):
    import logging

    table1 = "| A | B |\n|---|---|\n| 1 | 2 |"
    table2 = "A | B\n---|---\n3 | 4"

    pages = [
        PageResult(page_num=1, blocks=[PageBlock(type=BlockType.TABLE, text=table1)]),
        PageResult(page_num=2, blocks=[PageBlock(type=BlockType.TABLE, text=table2)]),
    ]

    with caplog.at_level(logging.WARNING):
        merged_pages = merge_continued_tables(pages)

    assert len(merged_pages) == 2
    assert len(merged_pages[0].blocks) == 1
    _assert_continuation_stub(merged_pages[1], into_page=1)

    assert "Column count mismatch" in caplog.text
    assert "Attempting reconciliation" in caplog.text

    merged_text = merged_pages[0].blocks[0].text
    assert "1 | 2" in merged_text
    assert "3 | 4" in merged_text


def test_merge_col_mismatch_trailing_empty(caplog):
    import logging

    table1 = "| A | B |   |\n|---|---|---|\n| 1 | 2 |   |"
    table2 = "| A | B |\n|---|---|\n| 3 | 4 |"

    pages = [
        PageResult(page_num=1, blocks=[PageBlock(type=BlockType.TABLE, text=table1)]),
        PageResult(page_num=2, blocks=[PageBlock(type=BlockType.TABLE, text=table2)]),
    ]

    with caplog.at_level(logging.WARNING):
        merged_pages = merge_continued_tables(pages)

    assert len(merged_pages) == 2
    assert len(merged_pages[0].blocks) == 1
    _assert_continuation_stub(merged_pages[1], into_page=1)

    assert "Column count mismatch" in caplog.text

    merged_text = merged_pages[0].blocks[0].text
    assert "1 | 2 |   |" in merged_text
    assert "3 | 4 |   |" in merged_text


def test_extract_metrics_yoy_verbs_and_plus_sign():
    m1 = extract_metrics("营业收入100.0亿元，同比增长15.2%")
    assert len(m1) == 1
    assert m1[0].name == "营收"
    assert m1[0].value == 100.0
    assert m1[0].yoy == 15.2

    m2 = extract_metrics("营业收入100.0亿元，同比+15.2%")
    assert len(m2) == 1
    assert m2[0].name == "营收"
    assert m2[0].value == 100.0
    assert m2[0].yoy == 15.2

    m3 = extract_metrics("营业收入100.0亿元，同比下降15.2%")
    assert len(m3) == 1
    assert m3[0].name == "营收"
    assert m3[0].value == 100.0
    assert m3[0].yoy == -15.2

    m4 = extract_metrics("营业收入100.0亿元，同比下降-15.2%")
    assert len(m4) == 1
    assert m4[0].name == "营收"
    assert m4[0].value == 100.0
    assert m4[0].yoy == -15.2

    m5 = extract_metrics("公司营收增长15.2%")
    assert len(m5) == 1
    assert m5[0].name == "营收"
    assert m5[0].value == 15.2
    assert m5[0].unit == "%"
    assert m5[0].yoy is None

    m6 = extract_metrics("公司营收下降15.2%")
    assert len(m6) == 1
    assert m6[0].name == "营收"
    assert m6[0].value == -15.2
    assert m6[0].unit == "%"
    assert m6[0].yoy is None

    m7 = extract_metrics("营业收入100.0亿元，15.2%同比")
    assert len(m7) == 1
    assert m7[0].name == "营收"
    assert m7[0].value == 100.0
    assert m7[0].yoy == 15.2

    m8 = extract_metrics("营业收入100.0亿元，15.2% 同比")
    assert len(m8) == 1
    assert m8[0].name == "营收"
    assert m8[0].value == 100.0
    assert m8[0].yoy == 15.2

    m9 = extract_metrics("营业收入100.0亿元，15.2% YoY")
    assert len(m9) == 1
    assert m9[0].name == "营收"
    assert m9[0].value == 100.0
    assert m9[0].yoy == 15.2

    m10 = extract_metrics("营业收入100.0亿元，15.2% QoQ")
    assert len(m10) == 1
    assert m10[0].name == "营收"
    assert m10[0].value == 100.0
    assert m10[0].qoq == 15.2

    m11 = extract_metrics("营业收入100.0亿元，同比上升15.2%")
    assert m11[0].yoy == 15.2

    m12 = extract_metrics("营业收入100.0亿元，同比增加15.2%")
    assert m12[0].yoy == 15.2

    m13 = extract_metrics("营业收入100.0亿元，同比下滑15.2%")
    assert m13[0].yoy == -15.2

    m14 = extract_metrics("营业收入100.0亿元，同比减少15.2%")
    assert m14[0].yoy == -15.2


def test_edge_case_metric_patterns():
    m1 = extract_metrics("营业收入100.0亿元（同比+15.2%）")
    assert len(m1) == 1
    assert m1[0].name == "营收"
    assert m1[0].value == 100.0
    assert m1[0].yoy == 15.2

    m2 = extract_metrics("营业收入100.0亿元（同比-15.2%）")
    assert len(m2) == 1
    assert m2[0].yoy == -15.2

    m3 = extract_metrics("营业收入100.0亿元（同比下降15.2%）")
    assert len(m3) == 1
    assert m3[0].yoy == -15.2

    m4 = extract_metrics("营业收入100.0亿元（+15.2%）")
    assert len(m4) == 1
    assert m4[0].yoy == 15.2

    m5 = extract_metrics("营业收入100.0亿元（-15.2%）")
    assert len(m5) == 1
    assert m5[0].yoy == -15.2

    m6 = extract_metrics("营业收入100.0亿元(+15.2%)")
    assert len(m6) == 1
    assert m6[0].yoy == 15.2

    m7 = extract_metrics("营业收入100.0亿元(-15.2%)")
    assert len(m7) == 1
    assert m7[0].yoy == -15.2

    m8 = extract_metrics("¥营业收入100.0亿元")
    assert len(m8) == 1
    assert m8[0].name == "营收"
    assert m8[0].value == 100.0
    assert m8[0].unit == "亿元"

    m9 = extract_metrics("营业收入¥100.0亿元")
    assert len(m9) == 1
    assert m9[0].name == "营收"
    assert m9[0].value == 100.0
    assert m9[0].unit == "亿元"

    m10 = extract_metrics("营业收入 RMB 100.0亿元")
    assert len(m10) == 1
    assert m10[0].name == "营收"
    assert m10[0].value == 100.0
    assert m10[0].unit == "亿元"

    m11 = extract_metrics("营业收入$100.0亿元")
    assert len(m11) == 1
    assert m11[0].name == "营收"
    assert m11[0].value == 100.0
    assert m11[0].unit == "亿元"

    m12 = extract_metrics("营业收入100-120亿元")
    assert len(m12) == 1
    assert m12[0].name == "营收"
    assert m12[0].value == 100.0
    assert m12[0].unit == "亿元"

    m13 = extract_metrics("营业收入100~120亿元")
    assert len(m13) == 1
    assert m13[0].name == "营收"
    assert m13[0].value == 100.0
    assert m13[0].unit == "亿元"

    m14 = extract_metrics("营业收入100至120亿元")
    assert len(m14) == 1
    assert m14[0].name == "营收"
    assert m14[0].value == 100.0
    assert m14[0].unit == "亿元"

    m15 = extract_metrics("2024H1营业收入100.0亿元")
    assert len(m15) == 1
    assert m15[0].name == "营收"
    assert m15[0].value == 100.0
    assert m15[0].unit == "亿元"

    m16 = extract_metrics("2024Q3营业收入100.0亿元")
    assert len(m16) == 1
    assert m16[0].name == "营收"
    assert m16[0].value == 100.0
    assert m16[0].unit == "亿元"

    m17 = extract_metrics("2024年H2营业收入100.0亿元")
    assert len(m17) == 1
    assert m17[0].name == "营收"
    assert m17[0].value == 100.0
    assert m17[0].unit == "亿元"


def test_merge_skips_new_captioned_table_with_same_header():
    """表24 / 表25 share a header but are different tables; do not merge."""
    from finreportparser.types import BBox

    table1 = "| A | B |\n|---|---|\n| 1 | 2 |"
    table2 = "| A | B |\n|---|---|\n| 3 | 4 |"
    pages = [
        PageResult(
            page_num=1,
            blocks=[PageBlock(type=BlockType.TABLE, text=table1, bbox=BBox(x0=50, y0=650, x1=500, y1=760))],
        ),
        PageResult(
            page_num=2,
            blocks=[
                PageBlock(type=BlockType.TEXT, text="表25：新一期回测", bbox=BBox(x0=50, y0=590, x1=300, y1=605)),
                PageBlock(type=BlockType.TABLE, text=table2, bbox=BBox(x0=50, y0=620, x1=500, y1=720)),
            ],
        ),
    ]
    merged = merge_continued_tables(pages)
    assert len(merged[0].blocks) == 1
    assert merged[0].blocks[0].text == table1
    assert any(b.type == BlockType.TABLE and b.text == table2 for b in merged[1].blocks)
    assert not any(b.metadata and b.metadata.get("continued_table") for b in merged[1].blocks)


def test_merge_allows_continuation_caption():
    """A caption containing 续 still merges the continued table."""
    from finreportparser.types import BBox

    table1 = "| A | B |\n|---|---|\n| 1 | 2 |"
    table2 = "| A | B |\n|---|---|\n| 3 | 4 |"
    pages = [
        PageResult(
            page_num=1,
            blocks=[PageBlock(type=BlockType.TABLE, text=table1, bbox=BBox(x0=50, y0=650, x1=500, y1=760))],
        ),
        PageResult(
            page_num=2,
            blocks=[
                PageBlock(type=BlockType.TEXT, text="表24（续）", bbox=BBox(x0=50, y0=590, x1=300, y1=605)),
                PageBlock(type=BlockType.TABLE, text=table2, bbox=BBox(x0=50, y0=620, x1=500, y1=720)),
            ],
        ),
    ]
    merged = merge_continued_tables(pages)
    assert "3 | 4" in (merged[0].blocks[0].text or "")

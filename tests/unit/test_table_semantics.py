from finreportparser.fusion.table_semantics import (
    TableSemantics,
    _is_separator_line,
    _is_total_row,
    _parse_markdown_rows,
    annotate_block,
    annotate_pages,
    classify_table,
)
from finreportparser.types import BlockType, PageBlock, PageResult

INCOME_TABLE = """| 项目 | 2022年 | 2021年 |
|---|---|---|
| 营业收入 | 100.00 | 80.00 |
| 营业成本 | 60.00 | 50.00 |
| 毛利 | 40.00 | 30.00 |
| 销售费用 | 5.00 | 4.00 |
| 管理费用 | 3.00 | 2.50 |
| 净利润 | 20.00 | 15.00 |
| 合计 | 180.00 | 140.00 |
"""


def test_classify_income_statement():
    sem = classify_table(INCOME_TABLE)
    assert sem.statement_type == "income_statement"
    assert sem.confidence > 0.5
    assert "营业收入" in sem.matched_keywords
    assert sem.row_count == 8
    assert sem.col_count == 3


BALANCE_TABLE = """| 项目 | 期末余额 | 期初余额 |
|---|---|---|
| 货币资金 | 50.00 | 40.00 |
| 应收账款 | 30.00 | 25.00 |
| 存货 | 20.00 | 18.00 |
| 固定资产 | 100.00 | 90.00 |
| 资产总计 | 200.00 | 173.00 |
| 短期借款 | 10.00 | 8.00 |
| 负债总计 | 50.00 | 40.00 |
| 所有者权益合计 | 150.00 | 133.00 |
"""


def test_classify_balance_sheet():
    sem = classify_table(BALANCE_TABLE)
    assert sem.statement_type == "balance_sheet"
    assert sem.confidence > 0.5
    assert "资产总计" in sem.matched_keywords
    assert sem.row_count == 9
    assert sem.col_count == 3


CASH_FLOW_TABLE = """| 项目 | 2022年 | 2021年 |
|---|---|---|
| 经营活动现金流 | 30.00 | 25.00 |
| 投资活动现金流 | -10.00 | -8.00 |
| 筹资活动现金流 | 5.00 | 3.00 |
| 现金净增加额 | 25.00 | 20.00 |
| 期末现金余额 | 50.00 | 25.00 |
| 合计 | 25.00 | 20.00 |
"""


def test_classify_cash_flow():
    sem = classify_table(CASH_FLOW_TABLE)
    assert sem.statement_type == "cash_flow"
    assert sem.confidence > 0.5
    assert "经营活动现金流" in sem.matched_keywords
    assert sem.row_count == 7
    assert sem.col_count == 3


def test_total_row_detection_income():
    sem = classify_table(INCOME_TABLE)
    assert len(sem.total_row_indices) >= 1
    assert sem.total_row_indices[-1] == sem.row_count - 1


def test_total_row_detection_balance():
    sem = classify_table(BALANCE_TABLE)
    assert len(sem.total_row_indices) >= 2
    assert "资产总计" in BALANCE_TABLE


def test_total_row_detection_cash_flow():
    sem = classify_table(CASH_FLOW_TABLE)
    assert len(sem.total_row_indices) >= 1


def test_total_row_keywords():
    assert _is_total_row(["合计", "100", "200"])
    assert _is_total_row(["总计", "100"])
    assert _is_total_row(["小计", "50"])
    assert _is_total_row(["Total", "100"])
    assert not _is_total_row(["营业收入", "100"])
    assert not _is_total_row(["", ""])


def test_header_row_detection():
    sem = classify_table(INCOME_TABLE)
    assert 0 in sem.header_row_indices


def test_header_row_no_separator():
    table = "| 项目 | 金额 |\n| 营业收入 | 100 |"
    sem = classify_table(table)
    assert 0 in sem.header_row_indices


def test_implicit_header_row():
    table = """| 100 | 200 |
|---|---|
| 营业收入 | 100 |
| 营业成本 | 60 |
| 项目 | 2022年 | 2021年 |
| 毛利 | 40 | 30 |
"""
    sem = classify_table(table)
    assert sem.header_row_indices == [3]


def test_implicit_header_row_units():
    table = """| 100 | 200 |
|---|---|
| 营业收入 | 100 |
| 营业成本 | 60 |
| 指标 | 亿元 | % |
| 毛利 | 40 | 30 |
"""
    sem = classify_table(table)
    assert sem.header_row_indices == [3]


def test_classify_empty_string():
    sem = classify_table("")
    assert sem.statement_type == "unknown"
    assert sem.confidence == 0.0
    assert sem.row_count == 0


def test_classify_whitespace_only():
    sem = classify_table("   \n  \n  ")
    assert sem.statement_type == "unknown"
    assert sem.confidence == 0.0


def test_classify_non_table_text():
    sem = classify_table("This is just plain text without any pipes.")
    assert sem.statement_type == "unknown"
    assert sem.confidence == 0.0


def test_classify_generic_table():
    table = "| A | B |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |"
    sem = classify_table(table)
    assert sem.statement_type == "unknown"
    assert sem.confidence == 0.0
    assert sem.row_count == 3
    assert sem.col_count == 2


def test_parse_markdown_rows_basic():
    md = "| A | B |\n|---|---|\n| 1 | 2 |"
    rows = _parse_markdown_rows(md)
    assert len(rows) == 2
    assert rows[0] == ["A", "B"]
    assert rows[1] == ["1", "2"]


def test_parse_markdown_rows_empty():
    assert _parse_markdown_rows("") == []
    assert _parse_markdown_rows("   ") == []


def test_parse_markdown_rows_no_pipes():
    assert _parse_markdown_rows("hello world") == []


def test_is_separator_line():
    assert _is_separator_line("|---|---|")
    assert _is_separator_line("|:---:|---:|")
    assert _is_separator_line("---|---")
    assert not _is_separator_line("| A | B |")
    assert not _is_separator_line("hello")


def test_table_semantics_defaults():
    sem = TableSemantics()
    assert sem.statement_type == "unknown"
    assert sem.header_row_indices == []
    assert sem.total_row_indices == []
    assert sem.confidence == 0.0
    assert sem.matched_keywords == []
    assert sem.row_count == 0
    assert sem.col_count == 0


def test_table_semantics_to_dict():
    sem = TableSemantics(
        statement_type="income_statement",
        header_row_indices=[0],
        total_row_indices=[5],
        confidence=0.8,
        matched_keywords=["营业收入"],
        row_count=6,
        col_count=3,
    )
    d = sem.to_dict()
    assert d["statement_type"] == "income_statement"
    assert d["header_row_indices"] == [0]
    assert d["total_row_indices"] == [5]
    assert d["confidence"] == 0.8
    assert d["matched_keywords"] == ["营业收入"]
    assert d["row_count"] == 6
    assert d["col_count"] == 3


def test_annotate_block_table():
    block = PageBlock(type=BlockType.TABLE, text=INCOME_TABLE)
    annotate_block(block)
    assert block.metadata is not None
    sem = block.metadata["table_semantics"]
    assert sem["statement_type"] == "income_statement"
    assert sem["confidence"] > 0.5
    assert 0 in sem["header_row_indices"]
    assert len(sem["total_row_indices"]) >= 1


def test_annotate_block_non_table():
    block = PageBlock(type=BlockType.TEXT, text="hello")
    annotate_block(block)
    assert block.metadata is None


def test_annotate_block_no_text():
    block = PageBlock(type=BlockType.TABLE, text=None)
    annotate_block(block)
    assert block.metadata is None


def test_annotate_block_preserves_existing_metadata():
    block = PageBlock(
        type=BlockType.TABLE,
        text=INCOME_TABLE,
        metadata={"source_pages": [1, 2]},
    )
    annotate_block(block)
    assert block.metadata["source_pages"] == [1, 2]
    assert "table_semantics" in block.metadata


def test_annotate_pages():
    pages = [
        PageResult(
            page_num=1,
            blocks=[
                PageBlock(type=BlockType.TABLE, text=INCOME_TABLE),
                PageBlock(type=BlockType.TEXT, text="hello"),
            ],
        ),
        PageResult(
            page_num=2,
            blocks=[
                PageBlock(type=BlockType.TABLE, text=BALANCE_TABLE),
            ],
        ),
    ]
    annotate_pages(pages)
    assert pages[0].blocks[0].metadata is not None
    assert pages[0].blocks[0].metadata["table_semantics"]["statement_type"] == "income_statement"
    assert pages[0].blocks[1].metadata is None
    assert pages[1].blocks[0].metadata is not None
    assert pages[1].blocks[0].metadata["table_semantics"]["statement_type"] == "balance_sheet"


def test_mixed_table_lower_confidence():
    mixed = """| 项目 | 金额 |
|---|---|
| 营业收入 | 100 |
| 资产总计 | 500 |
| 经营活动现金流 | 50 |
"""
    sem = classify_table(mixed)
    assert sem.statement_type != "unknown"
    assert sem.confidence < 0.8


def test_multiple_total_rows():
    table = """| 项目 | 金额 |
|---|---|
| 营业收入 | 100 |
| 小计 | 100 |
| 营业成本 | 60 |
| 合计 | 160 |
"""
    sem = classify_table(table)
    assert len(sem.total_row_indices) == 2


def test_total_keyword_variants():
    table = """| 项目 | 金额 |
|---|---|
| 营业收入 | 100 |
| 总计 | 100 |
"""
    sem = classify_table(table)
    assert len(sem.total_row_indices) == 1


def test_english_total_keyword():
    table = """| Item | Amount |
|---|---|
| Revenue | 100 |
| Total | 100 |
"""
    sem = classify_table(table)
    assert len(sem.total_row_indices) == 1


def test_module_importable():
    from finreportparser.fusion import table_semantics

    assert hasattr(table_semantics, "classify_table")
    assert hasattr(table_semantics, "annotate_block")
    assert hasattr(table_semantics, "annotate_pages")
    assert hasattr(table_semantics, "TableSemantics")

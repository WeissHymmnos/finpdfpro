import pytest
from finreportparser.types import PageResult, PageBlock, BlockType, DocumentResult, DocumentMetadata, QualityMode
from finreportparser.fusion.rules_numbers import parse_numbers, check_table_sum_consistency
from finreportparser.fusion.terms import canonicalize
from finreportparser.fusion.metrics import extract_metrics, metrics_to_markdown_table
from finreportparser.fusion.tables_cross_page import merge_continued_tables
from finreportparser.fusion.quality import run_quality_checks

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

def test_extract_metrics():
    text = "本期营业收入 12.3亿元，同比增长 10.5 YoY。归属于母公司股东的净利润 4.5亿元，环比 2.0 QoQ。销售毛利率 45.2%。"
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

def test_metrics_to_markdown_table():
    text = "营业收入 12.3亿元"
    metrics = extract_metrics(text, page_num=1)
    md = metrics_to_markdown_table(metrics)
    assert "| 营收 | 12.3 | 亿元 | - | - | 1 |" in md

def test_merge_continued_tables():
    table1 = "| A | B |\n|---|---|\n| 1 | 2 |"
    table2 = "| A | B |\n|---|---|\n| 3 | 4 |"
    
    pages = [
        PageResult(page_num=1, blocks=[PageBlock(type=BlockType.TABLE, text=table1)]),
        PageResult(page_num=2, blocks=[PageBlock(type=BlockType.TABLE, text=table2)])
    ]
    
    merged_pages = merge_continued_tables(pages)
    
    assert len(merged_pages) == 2
    assert len(merged_pages[0].blocks) == 1
    assert len(merged_pages[1].blocks) == 0
    
    merged_text = merged_pages[0].blocks[0].text
    assert "1 | 2" in merged_text
    assert "3 | 4" in merged_text
    assert merged_text.count("| A | B |") == 1
    
    assert merged_pages[0].blocks[0].metadata["source_pages"] == [1, 2]

def test_run_quality_checks():
    doc = DocumentResult(
        metadata=DocumentMetadata(source="test", mode=QualityMode.FAST),
        pages=[
            PageResult(page_num=1, blocks=[
                PageBlock(type=BlockType.TEXT, text="test", confidence=0.5),
                PageBlock(type=BlockType.TEXT, text="test2", confidence=0.9)
            ])
        ],
        metrics=[],
        mermaid=[]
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
        pages=[
            PageResult(page_num=1, blocks=[
                PageBlock(type=BlockType.TABLE, text=table_text)
            ])
        ],
        metrics=[],
        mermaid=[]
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
        PageResult(page_num=2, blocks=[PageBlock(type=BlockType.TABLE, text=table2)])
    ]
    
    merged_pages = merge_continued_tables(pages)
    
    assert len(merged_pages) == 2
    assert len(merged_pages[0].blocks) == 1
    assert len(merged_pages[1].blocks) == 0
    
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
        PageResult(page_num=3, blocks=[PageBlock(type=BlockType.TABLE, text=table3)])
    ]
    
    merged_pages = merge_continued_tables(pages)
    
    assert len(merged_pages) == 3
    assert len(merged_pages[0].blocks) == 1
    assert len(merged_pages[1].blocks) == 0
    assert len(merged_pages[2].blocks) == 0
    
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
        PageResult(page_num=2, blocks=[PageBlock(type=BlockType.TABLE, text=table2)])
    ]
    
    with caplog.at_level(logging.WARNING):
        merged_pages = merge_continued_tables(pages)
        
    assert len(merged_pages) == 2
    assert len(merged_pages[0].blocks) == 1
    assert len(merged_pages[1].blocks) == 1
    
    assert "Column count mismatch" in caplog.text

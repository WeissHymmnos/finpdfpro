#!/usr/bin/env python3
"""Generate synthetic Chinese broker-style research report PDFs for benchmarking.

Creates 5+ PDFs under tests/fixtures/broker/ with matching ground-truth JSON files.
All content is synthetic — no real broker data is used.

Usage:
    uv run python scripts/generate_broker_fixtures.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pymupdf as fitz  # PyMuPDF

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _cjk_font() -> fitz.Font:
    """Return a reusable CJK font buffer."""
    return fitz.Font("cjk")


def _draw_table(
    page: fitz.Page,
    font: fitz.Font,
    x: float,
    y: float,
    col_widths: list[float],
    row_height: float,
    header: list[str],
    rows: list[list[str]],
    fontsize: float = 9,
) -> float:
    """Draw a simple bordered table on *page* and return the y-position after the table.

    Uses insert_text + shape drawing (lines) to create a visible table structure.
    """
    total_w = sum(col_widths)
    n_rows = len(rows) + 1  # +1 for header

    # Draw horizontal lines
    shape = page.new_shape()
    for i in range(n_rows + 1):
        ly = y + i * row_height
        shape.draw_line(fitz.Point(x, ly), fitz.Point(x + total_w, ly))
    # Draw vertical lines
    cx = x
    for j in range(len(col_widths) + 1):
        shape.draw_line(fitz.Point(cx, y), fitz.Point(cx, y + n_rows * row_height))
        if j < len(col_widths):
            cx += col_widths[j]
    shape.finish(color=(0, 0, 0), width=0.5)
    shape.commit()

    # Insert header text
    page.insert_font(fontname="cjk", fontbuffer=font.buffer)
    cx = x
    for j, h in enumerate(header):
        page.insert_text(
            (cx + 3, y + row_height - 4),
            h,
            fontname="cjk",
            fontsize=fontsize,
        )
        cx += col_widths[j]

    # Insert row text
    for ri, row in enumerate(rows):
        ry = y + (ri + 1) * row_height
        cx = x
        for j, cell in enumerate(row):
            page.insert_text(
                (cx + 3, ry + row_height - 4),
                cell,
                fontname="cjk",
                fontsize=fontsize,
            )
            cx += col_widths[j]

    return y + n_rows * row_height


def _insert_paragraph(
    page: fitz.Page,
    font: fitz.Font,
    text: str,
    rect: fitz.Rect,
    fontsize: float = 10,
) -> None:
    """Insert a paragraph of CJK text into a rectangular area."""
    page.insert_font(fontname="cjk", fontbuffer=font.buffer)
    page.insert_textbox(rect, text, fontname="cjk", fontsize=fontsize)


def _set_toc(doc: fitz.Document, toc_entries: list[tuple[int, str, int]]) -> None:
    """Set PDF bookmarks / TOC.

    Args:
        doc: The fitz Document.
        toc_entries: List of (level, title, page) tuples. page is 1-based.
    """
    if not toc_entries:
        return
    # fitz expects [level, title, page] with page 1-based
    toc = [[lvl, title, page] for lvl, title, page in toc_entries]
    doc.set_toc(toc)


def _save(doc: fitz.Document, path: Path) -> None:
    doc.subset_fonts()
    doc.ez_save(str(path))
    doc.close()


# ---------------------------------------------------------------------------
# Broker report definitions
# ---------------------------------------------------------------------------


def _broker_01(out_dir: Path, font: fitz.Font) -> tuple[str, dict[str, Any]]:
    """Basic single-page report with TOC, one table, basic metrics."""
    doc = fitz.open()
    page = doc.new_page()
    page.insert_font(fontname="cjk", fontbuffer=font.buffer)

    # Title
    page.insert_text((50, 40), "某科技公司深度研究报告", fontname="cjk", fontsize=14)
    page.insert_text((50, 58), "——智能硬件赛道领军者", fontname="cjk", fontsize=10)

    # Body text
    _insert_paragraph(
        page,
        font,
        "投资要点：公司2025年实现营业收入100.0亿元，同比增长15.2%；归母净利润12.3亿元，"
        "同比增长18.5%。ROE为14.5%，当前PE为22倍，维持「买入」评级。",
        fitz.Rect(50, 80, 550, 140),
    )

    # Table
    _draw_table(
        page,
        font,
        x=50,
        y=160,
        col_widths=[120, 80, 80],
        row_height=22,
        header=["指标", "2024年", "2025年"],
        rows=[
            ["营业收入", "80.0亿元", "100.0亿元"],
            ["归母净利润", "10.0亿元", "12.3亿元"],
            ["ROE", "12.0%", "14.5%"],
        ],
    )

    _set_toc(
        doc,
        [
            (1, "投资要点", 1),
            (1, "财务概览", 1),
        ],
    )

    pdf_name = "broker_01.pdf"
    _save(doc, out_dir / pdf_name)

    truth = {
        "source": pdf_name,
        "tables": [
            {"page": 1, "rows": 3, "cols": 3, "header": ["指标", "2024年", "2025年"]},
        ],
        "metrics": [
            {"name": "营业收入", "value": 100.0, "unit": "亿元", "page": 1},
            {"name": "归母净利润", "value": 12.3, "unit": "亿元", "page": 1},
            {"name": "ROE", "value": 14.5, "unit": "%", "page": 1},
            {"name": "PE", "value": 22.0, "unit": "倍", "page": 1},
        ],
        "toc": [
            {"level": 1, "title": "投资要点", "page": 1},
            {"level": 1, "title": "财务概览", "page": 1},
        ],
        "cross_page_tables": [],
    }
    return pdf_name, truth


def _broker_02(out_dir: Path, font: fitz.Font) -> tuple[str, dict[str, Any]]:
    """Multi-page report with a cross-page table spanning 2 pages."""
    doc = fitz.open()

    # Page 1: Title + investment summary
    p1 = doc.new_page()
    p1.insert_font(fontname="cjk", fontbuffer=font.buffer)
    p1.insert_text((50, 40), "某新能源公司首次覆盖报告", fontname="cjk", fontsize=14)
    _insert_paragraph(
        p1,
        font,
        "投资要点：公司深耕新能源领域，2025年营收达到250.0亿元，同比增长30.0%。"
        "归母净利润30.0亿元，同比增长25.0%。ROE为16.0%，PE为18倍，给予「增持」评级。\n\n"
        "风险提示：原材料价格波动风险；下游需求不及预期。",
        fitz.Rect(50, 70, 550, 180),
    )

    # Page 2: Table part 1 (first 5 rows)
    p2 = doc.new_page()
    p2.insert_font(fontname="cjk", fontbuffer=font.buffer)
    p2.insert_text((50, 40), "财务数据预测表（续）", fontname="cjk", fontsize=12)

    table_rows_p2 = [
        ["2023年", "180.0亿元", "20.0亿元", "10.0%"],
        ["2024年", "200.0亿元", "24.0亿元", "12.0%"],
        ["2025年", "250.0亿元", "30.0亿元", "16.0%"],
        ["2026E", "300.0亿元", "38.0亿元", "18.0%"],
        ["2027E", "350.0亿元", "45.0亿元", "20.0%"],
    ]
    _draw_table(
        p2,
        font,
        x=50,
        y=70,
        col_widths=[80, 100, 100, 80],
        row_height=22,
        header=["年度", "营业收入", "归母净利润", "ROE"],
        rows=table_rows_p2,
    )

    # Page 3: Table part 2 (continuation — cross-page table)
    p3 = doc.new_page()
    p3.insert_font(fontname="cjk", fontbuffer=font.buffer)
    p3.insert_text((50, 40), "财务数据预测表（续）", fontname="cjk", fontsize=12)

    table_rows_p3 = [
        ["2028E", "400.0亿元", "52.0亿元", "22.0%"],
        ["2029E", "450.0亿元", "58.0亿元", "24.0%"],
        ["2030E", "500.0亿元", "65.0亿元", "25.0%"],
    ]
    _draw_table(
        p3,
        font,
        x=50,
        y=70,
        col_widths=[80, 100, 100, 80],
        row_height=22,
        header=["年度", "营业收入", "归母净利润", "ROE"],
        rows=table_rows_p3,
    )

    _set_toc(
        doc,
        [
            (1, "投资要点", 1),
            (1, "财务数据预测", 2),
        ],
    )

    pdf_name = "broker_02.pdf"
    _save(doc, out_dir / pdf_name)

    truth = {
        "source": pdf_name,
        "tables": [
            {"page": 2, "rows": 5, "cols": 4, "header": ["年度", "营业收入", "归母净利润", "ROE"]},
            {"page": 3, "rows": 3, "cols": 4, "header": ["年度", "营业收入", "归母净利润", "ROE"]},
        ],
        "metrics": [
            {"name": "营业收入", "value": 250.0, "unit": "亿元", "page": 1},
            {"name": "归母净利润", "value": 30.0, "unit": "亿元", "page": 1},
            {"name": "ROE", "value": 16.0, "unit": "%", "page": 1},
            {"name": "PE", "value": 18.0, "unit": "倍", "page": 1},
        ],
        "toc": [
            {"level": 1, "title": "投资要点", "page": 1},
            {"level": 1, "title": "财务数据预测", "page": 2},
        ],
        "cross_page_tables": [
            {
                "start_page": 2,
                "end_page": 3,
                "header": ["年度", "营业收入", "归母净利润", "ROE"],
                "total_rows": 8,
            },
        ],
    }
    return pdf_name, truth


def _broker_03(out_dir: Path, font: fitz.Font) -> tuple[str, dict[str, Any]]:
    """Report with no TOC, multiple tables on one page, detailed metrics."""
    doc = fitz.open()
    page = doc.new_page()
    page.insert_font(fontname="cjk", fontbuffer=font.buffer)

    page.insert_text((50, 40), "某医药公司业绩点评", fontname="cjk", fontsize=14)
    _insert_paragraph(
        page,
        font,
        "公司发布2025年三季报，实现营业收入50.0亿元，同比增长10.0%；归母净利润8.0亿元，"
        "同比增长12.0%。毛利率65.0%，净利率16.0%，ROE为11.0%，当前PE为35倍。",
        fitz.Rect(50, 65, 550, 120),
    )

    # Table 1: Quarterly metrics
    _draw_table(
        page,
        font,
        x=50,
        y=140,
        col_widths=[80, 80, 80, 80],
        row_height=20,
        header=["季度", "营收", "净利润", "毛利率"],
        rows=[
            ["Q1", "12.0亿元", "1.5亿元", "63.0%"],
            ["Q2", "13.0亿元", "2.0亿元", "64.0%"],
            ["Q3", "12.5亿元", "2.2亿元", "65.0%"],
            ["Q4", "12.5亿元", "2.3亿元", "67.0%"],
        ],
    )

    # Table 2: Valuation metrics
    _draw_table(
        page,
        font,
        x=50,
        y=260,
        col_widths=[100, 80, 80],
        row_height=20,
        header=["估值指标", "2024", "2025"],
        rows=[
            ["PE", "40倍", "35倍"],
            ["PB", "5.0倍", "4.5倍"],
            ["ROE", "10.0%", "11.0%"],
        ],
    )

    # No TOC for this one
    pdf_name = "broker_03.pdf"
    _save(doc, out_dir / pdf_name)

    truth = {
        "source": pdf_name,
        "tables": [
            {"page": 1, "rows": 4, "cols": 4, "header": ["季度", "营收", "净利润", "毛利率"]},
            {"page": 1, "rows": 3, "cols": 3, "header": ["估值指标", "2024", "2025"]},
        ],
        "metrics": [
            {"name": "营业收入", "value": 50.0, "unit": "亿元", "page": 1},
            {"name": "归母净利润", "value": 8.0, "unit": "亿元", "page": 1},
            {"name": "毛利率", "value": 65.0, "unit": "%", "page": 1},
            {"name": "净利率", "value": 16.0, "unit": "%", "page": 1},
            {"name": "ROE", "value": 11.0, "unit": "%", "page": 1},
            {"name": "PE", "value": 35.0, "unit": "倍", "page": 1},
            {"name": "PB", "value": 4.5, "unit": "倍", "page": 1},
        ],
        "toc": [],
        "cross_page_tables": [],
    }
    return pdf_name, truth


def _broker_04(out_dir: Path, font: fitz.Font) -> tuple[str, dict[str, Any]]:
    """Report with ROE/PE focus, 2 pages, TOC, one table per page."""
    doc = fitz.open()

    p1 = doc.new_page()
    p1.insert_font(fontname="cjk", fontbuffer=font.buffer)
    p1.insert_text((50, 40), "某消费公司盈利预测与估值报告", fontname="cjk", fontsize=14)
    _insert_paragraph(
        p1,
        font,
        "核心观点：公司作为消费品龙头，盈利能力持续提升。2025年营收120.0亿元，同比增长8.5%；"
        "归母净利润20.0亿元，同比增长12.0%。ROE达18.0%，PE为25倍，PB为3.5倍。"
        "维持「买入」评级，目标价35.0元。",
        fitz.Rect(50, 70, 550, 150),
    )

    _draw_table(
        p1,
        font,
        x=50,
        y=170,
        col_widths=[100, 80, 80, 80],
        row_height=20,
        header=["年度", "营收(亿元)", "净利润(亿元)", "ROE"],
        rows=[
            ["2023", "100.0", "15.0", "15.0%"],
            ["2024", "110.0", "18.0", "16.5%"],
            ["2025", "120.0", "20.0", "18.0%"],
        ],
    )

    p2 = doc.new_page()
    p2.insert_font(fontname="cjk", fontbuffer=font.buffer)
    p2.insert_text((50, 40), "估值对比与敏感性分析", fontname="cjk", fontsize=12)
    _insert_paragraph(
        p2,
        font,
        "估值分析：采用DCF和相对估值法，公司合理估值区间为30.0-38.0元。"
        "当前股价28.0元，仍有较大上涨空间。PE-band显示当前估值处于历史中枢以下。",
        fitz.Rect(50, 65, 550, 130),
    )

    _draw_table(
        p2,
        font,
        x=50,
        y=150,
        col_widths=[100, 80, 80],
        row_height=20,
        header=["估值方法", "目标价", "上行空间"],
        rows=[
            ["DCF", "35.0元", "25.0%"],
            ["PE相对法", "32.0元", "14.3%"],
            ["PB相对法", "30.0元", "7.1%"],
        ],
    )

    _set_toc(
        doc,
        [
            (1, "核心观点", 1),
            (1, "盈利预测", 1),
            (1, "估值分析", 2),
        ],
    )

    pdf_name = "broker_04.pdf"
    _save(doc, out_dir / pdf_name)

    truth = {
        "source": pdf_name,
        "tables": [
            {"page": 1, "rows": 3, "cols": 4, "header": ["年度", "营收(亿元)", "净利润(亿元)", "ROE"]},
            {"page": 2, "rows": 3, "cols": 3, "header": ["估值方法", "目标价", "上行空间"]},
        ],
        "metrics": [
            {"name": "营业收入", "value": 120.0, "unit": "亿元", "page": 1},
            {"name": "归母净利润", "value": 20.0, "unit": "亿元", "page": 1},
            {"name": "ROE", "value": 18.0, "unit": "%", "page": 1},
            {"name": "PE", "value": 25.0, "unit": "倍", "page": 1},
            {"name": "PB", "value": 3.5, "unit": "倍", "page": 1},
        ],
        "toc": [
            {"level": 1, "title": "核心观点", "page": 1},
            {"level": 1, "title": "盈利预测", "page": 1},
            {"level": 1, "title": "估值分析", "page": 2},
        ],
        "cross_page_tables": [],
    }
    return pdf_name, truth


def _broker_05(out_dir: Path, font: fitz.Font) -> tuple[str, dict[str, Any]]:
    """Complex multi-section report with TOC bookmarks, 3-page cross-page table."""
    doc = fitz.open()

    # Page 1: Cover + investment summary
    p1 = doc.new_page()
    p1.insert_font(fontname="cjk", fontbuffer=font.buffer)
    p1.insert_text((50, 40), "某半导体公司深度分析报告", fontname="cjk", fontsize=14)
    p1.insert_text((50, 58), "——国产替代加速，成长空间广阔", fontname="cjk", fontsize=10)
    _insert_paragraph(
        p1,
        font,
        "投资要点：\n"
        "1. 国产替代逻辑明确：公司在模拟芯片领域持续突破，2025年营收80.0亿元，同比增长40.0%。\n"
        "2. 盈利能力提升：归母净利润15.0亿元，同比增长50.0%。ROE为20.0%，PE为30倍。\n"
        "3. 行业空间广阔：全球模拟芯片市场规模约5000亿元，国产化率不足15%。\n"
        "4. 估值合理：当前PE为30倍，低于行业平均35倍，维持「买入」评级。",
        fitz.Rect(50, 80, 550, 220),
    )

    # Page 2: Table part 1 (first 6 rows)
    p2 = doc.new_page()
    p2.insert_font(fontname="cjk", fontbuffer=font.buffer)
    p2.insert_text((50, 40), "历年财务数据表", fontname="cjk", fontsize=12)

    rows_p2 = [
        ["2020", "30.0亿元", "3.0亿元", "8.0%", "25倍"],
        ["2021", "40.0亿元", "5.0亿元", "10.0%", "28倍"],
        ["2022", "50.0亿元", "8.0亿元", "12.0%", "26倍"],
        ["2023", "55.0亿元", "10.0亿元", "15.0%", "32倍"],
        ["2024", "60.0亿元", "10.0亿元", "18.0%", "35倍"],
        ["2025", "80.0亿元", "15.0亿元", "20.0%", "30倍"],
    ]
    _draw_table(
        p2,
        font,
        x=50,
        y=70,
        col_widths=[60, 90, 90, 70, 70],
        row_height=20,
        header=["年度", "营业收入", "归母净利润", "ROE", "PE"],
        rows=rows_p2,
    )

    # Page 3: Table part 2 (continuation — cross-page table)
    p3 = doc.new_page()
    p3.insert_font(fontname="cjk", fontbuffer=font.buffer)
    p3.insert_text((50, 40), "历年财务数据表（续）", fontname="cjk", fontsize=12)

    rows_p3 = [
        ["2026E", "100.0亿元", "20.0亿元", "22.0%", "25倍"],
        ["2027E", "120.0亿元", "26.0亿元", "24.0%", "22倍"],
        ["2028E", "140.0亿元", "32.0亿元", "25.0%", "20倍"],
        ["2029E", "160.0亿元", "38.0亿元", "26.0%", "18倍"],
    ]
    _draw_table(
        p3,
        font,
        x=50,
        y=70,
        col_widths=[60, 90, 90, 70, 70],
        row_height=20,
        header=["年度", "营业收入", "归母净利润", "ROE", "PE"],
        rows=rows_p3,
    )

    # Page 4: Risk analysis
    p4 = doc.new_page()
    p4.insert_font(fontname="cjk", fontbuffer=font.buffer)
    p4.insert_text((50, 40), "风险提示与总结", fontname="cjk", fontsize=12)
    _insert_paragraph(
        p4,
        font,
        "风险提示：\n"
        "1. 下游需求波动风险：消费电子需求复苏不及预期可能影响公司业绩。\n"
        "2. 竞争加剧风险：国内竞争对手增加可能导致价格战。\n"
        "3. 技术迭代风险：模拟芯片技术路线变化可能导致产品竞争力下降。\n"
        "4. 供应链风险：上游晶圆代工产能紧张可能影响交付。",
        fitz.Rect(50, 70, 550, 200),
    )

    _set_toc(
        doc,
        [
            (1, "投资要点", 1),
            (1, "历年财务数据", 2),
            (1, "风险提示与总结", 4),
        ],
    )

    pdf_name = "broker_05.pdf"
    _save(doc, out_dir / pdf_name)

    truth = {
        "source": pdf_name,
        "tables": [
            {"page": 2, "rows": 6, "cols": 5, "header": ["年度", "营业收入", "归母净利润", "ROE", "PE"]},
            {"page": 3, "rows": 4, "cols": 5, "header": ["年度", "营业收入", "归母净利润", "ROE", "PE"]},
        ],
        "metrics": [
            {"name": "营业收入", "value": 80.0, "unit": "亿元", "page": 1},
            {"name": "归母净利润", "value": 15.0, "unit": "亿元", "page": 1},
            {"name": "ROE", "value": 20.0, "unit": "%", "page": 1},
            {"name": "PE", "value": 30.0, "unit": "倍", "page": 1},
        ],
        "toc": [
            {"level": 1, "title": "投资要点", "page": 1},
            {"level": 1, "title": "历年财务数据", "page": 2},
            {"level": 1, "title": "风险提示与总结", "page": 4},
        ],
        "cross_page_tables": [
            {
                "start_page": 2,
                "end_page": 3,
                "header": ["年度", "营业收入", "归母净利润", "ROE", "PE"],
                "total_rows": 10,
            },
        ],
    }
    return pdf_name, truth


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

BROKERS = [
    _broker_01,
    _broker_02,
    _broker_03,
    _broker_04,
    _broker_05,
]


def generate_broker_fixtures() -> None:
    fixtures_dir = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "broker"
    fixtures_dir.mkdir(parents=True, exist_ok=True)

    font = _cjk_font()

    for broker_fn in BROKERS:
        pdf_name, truth = broker_fn(fixtures_dir, font)
        json_name = pdf_name.replace(".pdf", ".json")
        json_path = fixtures_dir / json_name
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(truth, f, ensure_ascii=False, indent=2)
        print(f"Generated {fixtures_dir / pdf_name}")
        print(f"Generated {json_path}")

    print(f"\nDone. {len(BROKERS)} broker fixtures generated in {fixtures_dir}")


if __name__ == "__main__":
    generate_broker_fixtures()

"""Text-layer table extraction — zero OCR/structure load path."""

from pathlib import Path

import pymupdf as fitz
import pytest

from finreportparser.extract.text_tables import extract_tables_from_page
from finreportparser.fusion.table_quality import score_table
from finreportparser.fusion.table_repair import repair_table_gfm


def _sample_pdf() -> Path:
    """Optional large local research PDF for manual/e2e table checks."""
    candidates = [
        Path.home() / "Documents/finpdfpro/【转债专题报告】转债量化手册：因子投资实践.pdf",
        Path(__file__).resolve().parents[2] / "【转债专题报告】转债量化手册：因子投资实践.pdf",
    ]
    for p in candidates:
        if p.is_file():
            return p
    pytest.skip("sample research PDF not available")


def test_extract_tables_from_real_research_page() -> None:
    """Real digital PDF page must yield repaired GFM tables without Paddle."""
    pdf = _sample_pdf()
    doc = fitz.open(str(pdf))
    # Page 9 (1-based) has 图表5 factor backtest table
    page = doc[8]
    extracts = extract_tables_from_page(page)
    doc.close()
    assert extracts, "expected at least one text-layer table on page 9"
    best = max(extracts, key=lambda e: score_table(repair_table_gfm(e.gfm).gfm))
    repaired = repair_table_gfm(best.gfm)
    gfm = repaired.gfm
    # Must look like a metric table
    assert "YTM" in gfm or "展示" in gfm or "%" in gfm
    assert score_table(gfm) >= 0.35
    # Header should not be a single glued blob
    header = gfm.split("\n")[0]
    assert header.count("|") >= 4


def test_extract_empty_on_blank_page() -> None:
    doc = fitz.open()
    page = doc.new_page()
    assert extract_tables_from_page(page) == []
    doc.close()


def test_extract_pipe_table_from_sample_digital() -> None:
    """Embedded ``|`` tables in digital fixtures must be recovered."""
    pdf = Path(__file__).resolve().parents[1] / "fixtures" / "sample_digital.pdf"
    if not pdf.is_file():
        pytest.skip("sample_digital.pdf missing")
    doc = fitz.open(str(pdf))
    extracts = extract_tables_from_page(doc[0])
    doc.close()
    assert extracts, "expected pipe-text table from sample_digital"
    gfm = "\n".join(e.gfm for e in extracts)
    assert "营业收入" in gfm or "归母净利润" in gfm
    assert "2024" in gfm or "2025" in gfm


def test_two_col_dense_metric_grid_is_tableish() -> None:
    """Preventive: 2-column Metric|Value grids must be accepted as tables."""
    from finreportparser.extract.text_tables import _is_tableish

    grid = [
        ["Metric", "Value"],
        ["Revenue", "100.0"],
        ["ROE", "14.5%"],
        ["SampleId", "0042"],
    ]
    assert _is_tableish(grid) is True


def test_header_row_without_digits_kept() -> None:
    """Label-only header rows (估值方法|目标价|上行空间) must not be dropped."""
    pdf = Path(__file__).resolve().parents[1] / "fixtures" / "broker" / "broker_04.pdf"
    if not pdf.is_file():
        pytest.skip("broker_04 missing")
    doc = fitz.open(str(pdf))
    extracts = extract_tables_from_page(doc[1])
    doc.close()
    assert extracts
    gfm = repair_table_gfm(extracts[0].gfm).gfm
    header = gfm.split("\n")[0]
    assert "估值方法" in header
    assert "目标价" in header
    assert "上行空间" in header
    assert "35.0" not in header  # values stay in body


def test_continued_table_leaves_page_stub() -> None:
    """Cross-page merge must not leave the continuation page empty."""
    from finreportparser.config import load_config
    from finreportparser.pipeline.orchestrator import parse_pdf
    from finreportparser.types import BlockType

    pdf = Path(__file__).resolve().parents[1] / "fixtures" / "broker" / "broker_02.pdf"
    if not pdf.is_file():
        pytest.skip("broker_02 missing")
    out = Path("/tmp/frp-test-continued")
    cfg = load_config(
        overrides={
            "mode": "fast",
            "resume": False,
            "out_dir": str(out),
            "cache_dir": str(out / ".cache"),
        }
    )
    doc = parse_pdf(pdf, cfg, out_dir=out, resume=False)
    assert len(doc.pages) >= 3
    page3 = next(p for p in doc.pages if p.page_num == 3)
    assert any(b.text for b in page3.blocks), "continuation page must retain a stub"
    # Merged body should live on page 2
    page2 = next(p for p in doc.pages if p.page_num == 2)
    tables = [b.text or "" for b in page2.blocks if b.type == BlockType.TABLE]
    blob = "\n".join(tables)
    assert "2028E" in blob or "2030E" in blob


def test_table_bbox_excludes_prose_above() -> None:
    """A prose line above a table must not be swallowed into the table bbox.

    sample_digital.pdf page 1 has one prose paragraph followed by a 3x3 table.
    Regression: the paragraph was counted as a table row, so the emitted bbox
    covered it; reconcile_text_with_bboxes then dropped the paragraph, losing
    the ``同比增长 15.2%`` content from the Markdown output.
    """
    pdf = Path(__file__).resolve().parents[1] / "fixtures" / "sample_digital.pdf"
    if not pdf.is_file():
        pytest.skip("sample_digital.pdf missing")
    doc = fitz.open(str(pdf))
    page = doc[0]
    words = page.get_text("words") or []
    extracts = extract_tables_from_page(page)
    doc.close()
    assert extracts, "expected table from sample_digital"
    table = max(extracts, key=lambda e: len(e.gfm))
    assert table.bbox is not None
    # Paragraph occupies the first text row (y ~ 37..53); table starts ~109.
    top_row_y0 = min(float(w[1]) for w in words)
    assert table.bbox.y0 > top_row_y0 + 20, "table bbox must not include the prose row"


def test_parse_keeps_prose_above_table() -> None:
    """End-to-end: prose above the table survives fast-mode parsing."""
    from finreportparser.config import load_config
    from finreportparser.pipeline.orchestrator import parse_pdf

    pdf = Path(__file__).resolve().parents[1] / "fixtures" / "sample_digital.pdf"
    if not pdf.is_file():
        pytest.skip("sample_digital.pdf missing")
    out = Path("/tmp/frp-test-prose-above-table")
    cfg = load_config(
        overrides={
            "mode": "fast",
            "resume": False,
            "out_dir": str(out),
            "cache_dir": str(out / ".cache"),
        }
    )
    doc = parse_pdf(pdf, cfg, out_dir=out, resume=False)
    text = "\n".join(b.text or "" for p in doc.pages for b in p.blocks)
    assert "15.2%" in text
    assert "同比增长" in text


def test_chinese_prose_row_with_digits_is_not_table_row() -> None:
    """A sentence with multiple full-width commas and 。 is prose, not a grid row."""
    from finreportparser.extract.text_tables import _row_looks_tabular, _Word

    words = [
        _Word(0, 0, 20, 10, "2025年度，公司实现营业收入"),
        _Word(25, 0, 40, 10, "100.0"),
        _Word(45, 0, 60, 10, "亿元，归母净利润"),
        _Word(65, 0, 75, 10, "12.3"),
        _Word(80, 0, 95, 10, "亿元，同比增长"),
        _Word(100, 0, 110, 10, "15.2%。"),
    ]
    assert _row_looks_tabular(words) is False
    # A similar-length table row without prose punctuation still passes.
    cells = [
        _Word(0, 0, 20, 10, "营业收入"),
        _Word(25, 0, 40, 10, "80.0亿元"),
        _Word(45, 0, 60, 10, "100.0亿元"),
    ]
    assert _row_looks_tabular(cells) is True


def test_new_header_row_splits_region() -> None:
    from finreportparser.extract.text_tables import _row_looks_like_new_header, _Word

    header = [_Word(0, 0, 20, 5, "估值指标"), _Word(30, 0, 50, 5, "2024"), _Word(60, 0, 80, 5, "2025")]
    assert _row_looks_like_new_header(header) is True
    data = [_Word(0, 0, 20, 5, "PE"), _Word(30, 0, 50, 5, "40倍"), _Word(60, 0, 80, 5, "35倍")]
    assert _row_looks_like_new_header(data) is False


def test_section_heading_row_is_not_tabular() -> None:
    from finreportparser.extract.text_tables import _row_looks_tabular, _Word

    row = [_Word(0, 0, 20, 10, "2.2 主要会计数据和财务指标")]
    assert _row_looks_tabular(row) is False
    data = [_Word(0, 0, 20, 10, "营业收入"), _Word(30, 0, 50, 10, "164,699")]
    assert _row_looks_tabular(data) is True

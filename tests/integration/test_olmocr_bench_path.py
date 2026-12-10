"""In-repo regression: shipped parse→markdown path for olmOCR-Bench unit styles.

Covers multi-column reading order, header/footer absence, and table cells
via real ``load_config`` + ``parse_pdf`` + ``render_markdown`` (no mocks of
the unit under test).
"""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz
import pytest

from finreportparser.config import load_config
from finreportparser.output.markdown import render_markdown
from finreportparser.pipeline.orchestrator import parse_pdf
from finreportparser.pipeline.reading_order import sort_blocks_reading_order
from finreportparser.types import BBox, BlockType, PageBlock

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "tests" / "fixtures"


def _parse_md(pdf: Path, tmp_path: Path, **overrides) -> str:
    odir = tmp_path / pdf.stem
    cfg = load_config(
        overrides={
            "profile": "lite",
            "resume": False,
            "out_dir": str(odir),
            "cache_dir": str(odir / ".cache"),
            "strip_headers_footers": True,
            "reading_order": "columns",
            **overrides,
        }
    )
    doc = parse_pdf(pdf, cfg, out_dir=odir, resume=False)
    return render_markdown(doc, strip_headers_footers=True)


def test_digital_table_cells_in_markdown(tmp_path: Path) -> None:
    pdf = FIXTURES / "sample_digital.pdf"
    assert pdf.is_file()
    md = _parse_md(pdf, tmp_path)
    # Table cell content expected by GFM structure
    assert "营业收入" in md or "归母" in md
    assert "|" in md
    assert "2024" in md or "2025" in md


def test_header_footer_strip_removes_broker_stamp(tmp_path: Path) -> None:
    """Synthetic page: body + top brand line; stamp must be absent when strip on."""
    pdf = tmp_path / "hf.pdf"
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 30), "固收研究", fontsize=10)
    page.insert_text((50, 200), "Body paragraph with ROE 14.5 percent remains.", fontsize=12)
    page.insert_text((50, 820), "请务必阅读正文之后的信息披露和法律声明", fontsize=8)
    doc.save(pdf)
    doc.close()

    md = _parse_md(pdf, tmp_path / "out")
    assert "ROE" in md or "14.5" in md
    assert "固收研究" not in md
    assert "请务必阅读正文之后" not in md


def test_multicolumn_reading_order_sort() -> None:
    """Column-aware order: full-width title, then left column, then right."""
    title = PageBlock(
        type=BlockType.TEXT,
        text="TITLE",
        bbox=BBox(x0=20, y0=10, x1=580, y1=30),
    )
    left = PageBlock(
        type=BlockType.TEXT,
        text="LEFT_COL",
        bbox=BBox(x0=40, y0=100, x1=200, y1=120),
    )
    right = PageBlock(
        type=BlockType.TEXT,
        text="RIGHT_COL",
        bbox=BBox(x0=360, y0=100, x1=520, y1=120),
    )
    ordered = sort_blocks_reading_order([right, left, title], mode="columns", page_width=600)
    texts = [b.text for b in ordered]
    assert texts[0] == "TITLE"
    assert texts.index("LEFT_COL") < texts.index("RIGHT_COL")


def test_multicolumn_pdf_shipped_parse_markdown_order(tmp_path: Path) -> None:
    """Real dual-column fixture through parse_pdf → render_markdown.

    Asserts left-column unique tokens appear before right-column tokens in
    the shipped markdown output (olmOCR-Bench order unit-test style).
    """
    pdf = FIXTURES / "sample_multicolumn.pdf"
    assert pdf.is_file(), "sample_multicolumn.pdf fixture missing"
    md = _parse_md(
        pdf,
        tmp_path,
        reading_order="columns",
        append_text_layer=False,
        strip_headers_footers=True,
    )
    # Presence of both columns (unique tokens from sample_multicolumn.pdf)
    assert "LEFT_MARK_A" in md
    assert "RIGHT_MARK_A" in md
    assert "LEFT_MARK_B" in md
    assert "RIGHT_MARK_B" in md
    # Reading order: left markers before right markers in linearized markdown
    i_left = md.index("LEFT_MARK_A")
    i_right = md.index("RIGHT_MARK_A")
    assert i_left < i_right, f"left column should precede right in MD:\n{md[:800]}"
    assert md.index("LEFT_MARK_B") < md.index("RIGHT_MARK_B")


def test_broker_table_and_body_shipped_path(tmp_path: Path) -> None:
    pdf = FIXTURES / "broker" / "broker_01.pdf"
    if not pdf.is_file():
        pytest.skip("broker fixture missing")
    md = _parse_md(pdf, tmp_path)
    assert "营业收入" in md or "归母" in md
    assert len(md) > 50

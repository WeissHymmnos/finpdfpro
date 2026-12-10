"""Vertical quality gates for Chinese financial PDF credibility.

All tests drive shipped helpers / parse_pdf (no reimplementation of gates).
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pymupdf as fitz

from finreportparser.config import load_config
from finreportparser.extract.pdf_text import extract_document_text
from finreportparser.fusion.table_quality import is_acceptable_table, score_table
from finreportparser.pipeline.orchestrator import parse_pdf
from finreportparser.pipeline.page_router import classify_page, route_page
from finreportparser.types import BlockType, PageBlock, PageClass, PageResult, QualityMode


def test_dual_panel_intercept_junk_rejected_by_shipped_score() -> None:
    """Academic dual-panel Intercept debris must not pass the quality gate."""
    junk = """| B: | E: |  | for |
| --- | --- | --- | --- |
|  | PCT | PCT | percentage, |
| Intercept | Intercept |  | US |
| Panel rn-1 | OS 5% Panel rn-1 | OS 5% | period p-values |
| r1 | R2 R2 N r1 | R2 R2 N |  |
"""
    assert score_table(junk) == 0.0
    assert not is_acceptable_table(junk)


def test_chinese_finance_table_still_acceptable() -> None:
    good = """| 财务指标 | 2024年 | 2025年 |
| --- | --- | --- |
| 营业收入 | 80.0亿元 | 100.0亿元 |
| 归母净利润 | 10.0亿元 | 12.3亿元 |
"""
    assert score_table(good) >= 0.42
    assert is_acceptable_table(good)


def test_table_caption_classifies_as_table_candidate() -> None:
    page = PageResult(
        page_num=1,
        blocks=[PageBlock(type=BlockType.TEXT, text="TABLE 1. Summary statistics for market returns.")],
        needs_ocr=False,
    )
    assert classify_page(page) == PageClass.TABLE_CANDIDATE
    decision = route_page(page, QualityMode.BALANCED)
    assert decision.run_structure is True


def test_english_long_text_does_not_force_needs_ocr() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        p = Path(tmpdir) / "en.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text(
            (72, 72),
            ("This English research abstract contains no Chinese characters. " * 8),
            fontsize=11,
        )
        doc.save(p)
        doc.close()
        pages = extract_document_text(p)
        assert pages[0].needs_ocr is False


def test_broker_01_lite_yields_acceptable_table(tmp_path: Path) -> None:
    pdf = Path(__file__).resolve().parents[1] / "fixtures" / "broker" / "broker_01.pdf"
    if not pdf.is_file():
        return
    cfg = load_config(
        overrides={
            "profile": "lite",
            "resume": False,
            "out_dir": str(tmp_path),
            "cache_dir": str(tmp_path / ".cache"),
        }
    )
    doc = parse_pdf(pdf, cfg, out_dir=tmp_path, resume=False)
    tables = [b.text or "" for p in doc.pages for b in p.blocks if b.type == BlockType.TABLE and b.text]
    assert tables
    assert any(is_acceptable_table(t) for t in tables)
    blob = "\n".join(tables)
    assert "营业收入" in blob or "ROE" in blob or "归母" in blob

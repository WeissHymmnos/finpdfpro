"""Lightweight quality regression gates (no external models).

Uses shipped sample PDFs under tests/fixtures.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from finreportparser.config import load_config
from finreportparser.pipeline.orchestrator import parse_pdf
from finreportparser.types import BlockType

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.mark.parametrize(
    "pdf_name,min_pages",
    [
        ("sample_digital.pdf", 1),
        ("sample_english.pdf", 1),
    ],
)
def test_lite_fixture_gate(pdf_name: str, min_pages: int, tmp_path: Path) -> None:
    pdf = FIXTURES / pdf_name
    if not pdf.is_file():
        pytest.skip(f"fixture missing: {pdf}")

    cfg = load_config(
        overrides={
            "profile": "lite",
            "out_dir": str(tmp_path),
            "resume": False,
            "cache_dir": str(tmp_path / ".cache"),
        }
    )
    doc = parse_pdf(pdf, cfg, out_dir=tmp_path, resume=False)
    assert len(doc.pages) >= min_pages

    # No residual classified header/footer blocks
    for page in doc.pages:
        for block in page.blocks:
            assert block.type not in (BlockType.HEADER, BlockType.FOOTER)

    # Document should produce some extractable text on digital samples
    text_chars = sum(len(b.text or "") for p in doc.pages for b in p.blocks)
    assert text_chars > 0


def test_blank_pdf_does_not_crash(tmp_path: Path) -> None:
    pdf = FIXTURES / "sample_blank.pdf"
    if not pdf.is_file():
        pytest.skip("blank fixture missing")
    cfg = load_config(
        overrides={
            "profile": "lite",
            "out_dir": str(tmp_path),
            "resume": False,
            "cache_dir": str(tmp_path / ".cache"),
        }
    )
    doc = parse_pdf(pdf, cfg, out_dir=tmp_path, resume=False)
    assert len(doc.pages) >= 1


def test_table_lexicon_importable():
    from finreportparser.fusion.table_lexicon import (
        _HEADER_TOKENS,
        _OCR_PHRASE_FIXES,
        _STANDARD_FACTOR_HEADERS,
    )
    from finreportparser.fusion.table_repair import apply_ocr_phrase_fixes, repair_table_gfm

    assert "年化收益率" in _HEADER_TOKENS
    assert len(_OCR_PHRASE_FIXES) > 10
    assert len(_STANDARD_FACTOR_HEADERS) >= 5
    assert "溢价" in apply_ocr_phrase_fixes("温价率")
    res = repair_table_gfm("| a | b |\n|---|---|\n| 1 | 2 |")
    assert res.gfm

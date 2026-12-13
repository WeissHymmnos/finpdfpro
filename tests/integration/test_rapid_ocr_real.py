"""Real RapidOCR smoke test (optional small balanced OCR backend)."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("rapidocr_onnxruntime")

import fitz  # noqa: E402

from finreportparser.extract.pdf_images import render_full_page  # noqa: E402
from finreportparser.ocr.rapid_ocr import RapidOcrEngine  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def test_real_rapidocr_reads_digital_cover() -> None:
    pdf_path = FIXTURES / "sample_digital.pdf"
    pdf = fitz.open(pdf_path)
    image = render_full_page(pdf[0], max_edge=1024, dpi=200)
    engine = RapidOcrEngine()
    try:
        lines = engine.predict(image)
    finally:
        engine.unload()
    assert lines
    assert any(len(line.text.strip()) >= 2 for line in lines)


def test_balanced_parses_rasterized_page(tmp_path: Path) -> None:
    """The default balanced profile must OCR a text-less raster page."""
    import fitz

    from finreportparser.config import load_config
    from finreportparser.pipeline.orchestrator import parse_pdf

    source = fitz.open(FIXTURES / "sample_digital.pdf")
    pix = source[0].get_pixmap(dpi=200)
    scanned = fitz.open()
    page = scanned.new_page(width=source[0].rect.width, height=source[0].rect.height)
    page.insert_image(page.rect, stream=pix.tobytes("png"))
    scanned_path = tmp_path / "scanned.pdf"
    scanned.save(scanned_path)
    scanned.close()

    cfg = load_config(
        overrides={
            "profile": "balanced",
            "max_pages": 1,
            "out_dir": str(tmp_path / "out"),
            "cache_dir": str(tmp_path / "cache"),
            "resume": False,
        }
    )
    doc = parse_pdf(scanned_path, cfg, resume=False)
    text = "\n".join(block.text or "" for p in doc.pages for block in p.blocks)
    assert len(text.strip()) > 20
    assert any("\u4e00" <= ch <= "\u9fff" for ch in text)

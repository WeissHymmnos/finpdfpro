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

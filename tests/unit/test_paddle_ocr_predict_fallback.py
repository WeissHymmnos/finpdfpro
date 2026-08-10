"""Regression: PaddleOcrEngine.predict must not raise UnboundLocalError.

Quality-profile OCR pages failed with:
  cannot access local variable 'result' where it is not associated with a value
when the engine lacked a working ``predict`` path.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from finreportparser.ocr.paddle_ocr import PaddleOcrEngine, _parse_ocr_result


def test_parse_ocr_result_empty():
    assert _parse_ocr_result(None) == []
    assert _parse_ocr_result([]) == []


def _png_bytes(size: int = 8) -> bytes:
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (size, size), color=(255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def _paddle_v2_page(text: str, conf: float = 0.99):
    """PaddleOCR 2.x layout: list[page] where page is list of [bbox, (text, conf)]."""
    bbox = [[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0]]
    return [[[bbox, (text, conf)]]]


def test_predict_without_predict_method_falls_back_to_ocr():
    """Engine with only .ocr() must not UnboundLocalError on result."""
    engine = PaddleOcrEngine.__new__(PaddleOcrEngine)
    engine.lang = "ch"
    engine.cpu_threads = 2
    engine.enable_hpi = False

    mock_engine = MagicMock(spec=["ocr"])  # no predict attribute
    mock_engine.ocr.return_value = _paddle_v2_page("营业收入", 0.99)
    engine._engine = mock_engine

    lines = engine.predict(_png_bytes())
    assert len(lines) == 1
    assert lines[0].text == "营业收入"
    mock_engine.ocr.assert_called()


def test_predict_failed_falls_back_to_ocr():
    engine = PaddleOcrEngine.__new__(PaddleOcrEngine)
    engine.lang = "ch"
    engine.cpu_threads = 2
    engine.enable_hpi = False

    mock_engine = MagicMock()
    mock_engine.predict.side_effect = RuntimeError("boom")
    mock_engine.ocr.return_value = _paddle_v2_page("净利润", 0.95)
    engine._engine = mock_engine

    lines = engine.predict(_png_bytes())
    assert len(lines) == 1
    assert "净" in lines[0].text


def test_predict_both_fail_returns_empty_not_raise():
    engine = PaddleOcrEngine.__new__(PaddleOcrEngine)
    engine.lang = "ch"
    engine.cpu_threads = 2
    engine.enable_hpi = False

    mock_engine = MagicMock()
    mock_engine.predict.side_effect = RuntimeError("no predict")
    mock_engine.ocr.side_effect = RuntimeError("no ocr")
    engine._engine = mock_engine

    lines = engine.predict(_png_bytes(4))
    assert lines == []

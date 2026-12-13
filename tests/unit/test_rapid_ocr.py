"""Small RapidOCR backend parsing (no model download required)."""

from finreportparser.ocr.rapid_ocr import RapidOcrEngine, parse_rapidocr_result


def test_parse_rapidocr_result_tuple_with_boxes():
    box = [[0, 0], [10, 0], [10, 5], [0, 5]]
    result = ([[box, "公司代码：600519", 0.99]], [0.1])
    lines = parse_rapidocr_result(result)
    assert len(lines) == 1
    assert lines[0].text == "公司代码：600519"
    assert lines[0].confidence == 0.99
    assert lines[0].bbox is not None


def test_parse_rapidocr_result_filters_low_confidence():
    assert parse_rapidocr_result([[None, "noise", 0.01], [None, "", 1.0]]) == []


def test_rapid_engine_is_lazy():
    engine = RapidOcrEngine()
    assert engine._engine is None
    engine.unload()

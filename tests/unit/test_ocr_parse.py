"""Unit tests for PaddleOCR result parsing (no paddle installed required)."""

from __future__ import annotations

from finreportparser.ocr.paddle_ocr import _parse_ocr_result, _to_quad
from finreportparser.pipeline.orchestrator import _is_noise_chart, ocr_lines_to_blocks
from finreportparser.types import ChartClassification, ChartMeta, ChartType


def test_parse_paddle_v2_layout():
    # [[[bbox, (text, conf)], ...]]
    result = [
        [
            [[[0, 0], [10, 0], [10, 5], [0, 5]], ("归母净利润", 0.98)],
            [[[0, 10], [20, 10], [20, 15], [0, 15]], ("12.3亿元", 0.95)],
        ]
    ]
    lines = _parse_ocr_result(result)
    assert len(lines) == 2
    assert lines[0].text == "归母净利润"
    assert lines[0].confidence == 0.98
    assert lines[0].bbox is not None


def test_parse_paddle_v3_dict_layout():
    result = [
        {
            "rec_texts": ["营业收入", "100.0", ""],
            "rec_scores": [0.99, 0.9, 0.1],
            "rec_polys": [
                [[0, 0], [10, 0], [10, 5], [0, 5]],
                [[0, 10], [8, 10], [8, 14], [0, 14]],
                None,
            ],
        }
    ]
    lines = _parse_ocr_result(result)
    assert len(lines) == 2  # empty + low conf dropped if conf < 0.25
    assert lines[0].text == "营业收入"
    assert lines[1].text == "100.0"


def test_parse_paddle_v3_attribute_style():
    class FakeOCRResult:
        def __init__(self):
            self.rec_texts = ["因子IC"]
            self.rec_scores = [0.88]
            self.dt_polys = [[[1, 1], [5, 1], [5, 3], [1, 3]]]

    lines = _parse_ocr_result([FakeOCRResult()])
    assert len(lines) == 1
    assert lines[0].text == "因子IC"
    assert lines[0].bbox is not None


def test_drop_low_confidence():
    result = [[[[0, 0], [1, 0], [1, 1], [0, 1]], ("噪声", 0.1)]]
    assert _parse_ocr_result([result]) == []


def test_zero_bbox_becomes_none():
    assert _to_quad([0, 0, 0, 0]) is None
    assert _to_quad([[0, 0], [0, 0], [0, 0], [0, 0]]) is None


def test_ocr_lines_to_blocks_filters():
    class L:
        def __init__(self, text, conf, bbox=None):
            self.text = text
            self.confidence = conf
            self.bbox = bbox

    blocks = ocr_lines_to_blocks(
        [
            L("ok", 0.9, [[0, 0], [10, 0], [10, 5], [0, 5]]),
            L("  ", 0.9, None),
            L("low", 0.1, None),
        ]
    )
    assert len(blocks) == 1
    assert blocks[0].text == "ok"
    assert blocks[0].bbox is not None


def test_noise_chart_filter():
    assert _is_noise_chart(
        ChartMeta(
            chart_type="other",
            title="logo",
            description="x",
            data_points=[],
            classification=ChartClassification(chart_type=ChartType.OTHER, confidence=0.1, source="vlm"),
        )
    )
    assert not _is_noise_chart(
        ChartMeta(
            chart_type="bar",
            title="营收柱状图",
            description="各季度营收柱状图，Q1 100，Q2 200，呈现上升趋势。",
            data_points=[{"text": "Q1"}],
        )
    )


def test_ocr_line_type_preserved_for_formula_elements():
    """Pix2Text page-element types must survive into FORMULA blocks.

    Regression: ``OcrLine`` lacked a ``type`` field, so ``OcrLine(type=...)``
    raised TypeError (caught → empty result) and every element fell back to
    plain text, losing display/inline formula classification.
    """
    from finreportparser.ocr.base import OcrLine
    from finreportparser.types import BlockType

    line = OcrLine(
        text=r"E = mc^2",
        confidence=1.0,
        bbox=[[0, 0], [10, 0], [10, 5], [0, 5]],
        type="embedding",
    )
    blocks = ocr_lines_to_blocks([line])
    assert len(blocks) == 1
    assert blocks[0].type is BlockType.FORMULA
    assert (blocks[0].metadata or {})["formula_meta"]["source"] == "pix2text"


def test_page_block_type_keeps_enum_and_formula_meta_accepts_smolvlm():
    """Schema guards: PageBlock.type must stay a BlockType; SmolVLM source is valid."""
    from finreportparser.types import BlockType, FormulaMeta, PageBlock

    assert PageBlock(type=BlockType.TABLE).type is BlockType.TABLE
    assert FormulaMeta(latex="x=1", source="smolvlm").source == "smolvlm"

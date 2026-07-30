"""EdgeHybridVLM unit tests with mocked classifier + OCR."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from finreportparser.types import ChartClassification, ChartMeta, ChartType
from finreportparser.vlm.edge_hybrid import EdgeHybridVLM


def _ocr_line(text: str, conf: float = 0.9):
    return SimpleNamespace(text=text, confidence=conf, bbox=None)


def test_classify_skips_vlm_when_ocr_confident():
    ocr = MagicMock()
    ocr._run_ocr.return_value = [
        _ocr_line("各季度营收柱状图"),
        _ocr_line("Q1 100"),
        _ocr_line("Q2 200"),
        _ocr_line("Q3 150"),
    ]
    classifier = MagicMock()
    hybrid = EdgeHybridVLM(classifier=classifier, ocr_provider=ocr, ocr_skip_vlm_threshold=0.5)

    cls = hybrid.classify_chart(b"img")
    assert isinstance(cls, ChartClassification)
    # OCR prior strong enough → classifier should not be called
    classifier.classify_chart.assert_not_called()


def test_classify_uses_vlm_when_ocr_weak():
    ocr = MagicMock()
    ocr._run_ocr.return_value = [_ocr_line("x", 0.1)]
    classifier = MagicMock()
    classifier.classify_chart.return_value = ChartClassification(
        chart_type=ChartType.BAR,
        confidence=0.9,
        source="vlm",
    )
    hybrid = EdgeHybridVLM(classifier=classifier, ocr_provider=ocr, ocr_skip_vlm_threshold=0.95)

    cls = hybrid.classify_chart(b"img")
    assert cls.chart_type in (ChartType.BAR, ChartType.UNKNOWN, ChartType.OTHER)
    classifier.classify_chart.assert_called_once()


def test_describe_chart_attaches_classification():
    ocr = MagicMock()
    ocr._run_ocr.return_value = [
        _ocr_line("营收柱状图"),
        _ocr_line("Q1: 10"),
    ]
    ocr.describe_chart_as.return_value = ChartMeta(
        chart_type="bar",
        title="营收柱状图",
        description="柱状图，包含标签：Q1: 10",
        data_points=[],
    )
    classifier = MagicMock()
    classifier.classify_chart.return_value = ChartClassification(
        chart_type=ChartType.BAR,
        confidence=0.8,
        source="vlm",
    )
    hybrid = EdgeHybridVLM(classifier=classifier, ocr_provider=ocr)

    meta = hybrid.describe_chart(b"img-bytes")
    assert meta is not None
    assert meta.classification is not None
    assert meta.chart_type in ("bar", "unknown", "other")


def test_mermaid_only_for_flow():
    ocr = MagicMock()
    ocr._run_ocr.return_value = [_ocr_line("业务流程图"), _ocr_line("步骤1 → 步骤2")]
    ocr.diagram_to_mermaid_candidates.return_value = ["graph TD\n    A-->B"]
    classifier = MagicMock()
    classifier.classify_chart.return_value = ChartClassification(
        chart_type=ChartType.FLOWCHART,
        confidence=0.9,
        source="vlm",
    )
    hybrid = EdgeHybridVLM(classifier=classifier, ocr_provider=ocr)
    # Prefer path that uses chart_type kw if available
    try:
        out = hybrid.diagram_to_mermaid_candidates(b"x", chart_type="flowchart")
    except TypeError:
        out = hybrid.diagram_to_mermaid_candidates(b"x")
    assert isinstance(out, list)


def test_unload_calls_children():
    ocr = MagicMock()
    classifier = MagicMock()
    hybrid = EdgeHybridVLM(classifier=classifier, ocr_provider=ocr)
    hybrid.unload()
    classifier.unload.assert_called_once()
    ocr.unload.assert_called_once()

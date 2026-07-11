from unittest.mock import MagicMock, patch
from finreportparser.vlm.paddle_vl import PaddleVLProvider
from finreportparser.types import ChartMeta
from finreportparser.ocr.base import OcrLine


def _make_ocr_lines(*pairs):
    lines = []
    for text, conf in pairs:
        lines.append(OcrLine(text=text, confidence=conf, bbox=None))
    return lines


def test_paddle_vl_provider_no_backend():
    provider = PaddleVLProvider(model_client=None)
    provider.has_paddle = False

    chart_meta = provider.describe_chart(b"fake_image")
    assert chart_meta is not None
    assert chart_meta.chart_type == "unknown"
    assert "not installed" in chart_meta.description

    mermaid = provider.diagram_to_mermaid_candidates(b"fake_image")
    assert mermaid == []

    provider.unload()


def test_paddle_vl_provider_with_mock_backend():
    mock_client = MagicMock()
    mock_client.describe_chart.return_value = ChartMeta(
        chart_type="bar",
        title="Mock Chart",
        description="Mock description",
        data_points=[]
    )
    mock_client.diagram_to_mermaid_candidates.return_value = ["graph TD;\n    A-->B;"]

    provider = PaddleVLProvider(model_client=mock_client)
    provider.has_paddle = True

    chart_meta = provider.describe_chart(b"fake_image")
    assert chart_meta is not None
    assert chart_meta.chart_type == "bar"
    assert chart_meta.title == "Mock Chart"

    mermaid = provider.diagram_to_mermaid_candidates(b"fake_image")
    assert mermaid == ["graph TD;\n    A-->B;"]

    provider.unload()
    mock_client.unload.assert_called_once()


def test_paddle_vl_provider_with_mock_backend_no_methods():
    mock_client = MagicMock(spec=[])

    provider = PaddleVLProvider(model_client=mock_client)
    provider.has_paddle = True

    with patch.object(provider, "_run_ocr", return_value=[]):
        chart_meta = provider.describe_chart(b"fake_image")

    assert chart_meta is not None
    assert chart_meta.chart_type == "unknown"
    assert chart_meta.title == "Chart"
    assert "no text detected" in chart_meta.description

    with patch.object(provider, "_run_ocr", return_value=[]):
        mermaid = provider.diagram_to_mermaid_candidates(b"fake_image")
    assert mermaid == []

    provider.unload()


def test_paddle_vl_local_ocr_bar_chart():
    provider = PaddleVLProvider(model_client=None)
    provider.has_paddle = True

    fake_lines = _make_ocr_lines(
        ("各季度营收柱状图", 0.98),
        ("Q1: 100万", 0.95),
        ("Q2: 200万", 0.93),
    )

    with patch.object(provider, "_run_ocr", return_value=fake_lines):
        meta = provider.describe_chart(b"fake_image")

    assert meta is not None
    assert meta.chart_type == "bar"
    assert meta.title == "各季度营收柱状图"
    assert "Q1: 100万" in meta.description
    assert "Q2: 200万" in meta.description
    assert meta.data_points is not None
    assert len(meta.data_points) == 3
    assert meta.data_points[0]["text"] == "各季度营收柱状图"
    assert meta.data_points[0]["confidence"] == 0.98

    provider.unload()


def test_paddle_vl_local_ocr_line_chart():
    provider = PaddleVLProvider(model_client=None)
    provider.has_paddle = True

    fake_lines = _make_ocr_lines(
        ("股价折线图", 0.97),
        ("2024-01", 0.90),
    )

    with patch.object(provider, "_run_ocr", return_value=fake_lines):
        meta = provider.describe_chart(b"fake_image")

    assert meta is not None
    assert meta.chart_type == "line"
    assert meta.title == "股价折线图"

    provider.unload()


def test_paddle_vl_local_ocr_pie_chart():
    provider = PaddleVLProvider(model_client=None)
    provider.has_paddle = True

    fake_lines = _make_ocr_lines(
        ("行业占比饼图", 0.96),
        ("科技 30%", 0.92),
    )

    with patch.object(provider, "_run_ocr", return_value=fake_lines):
        meta = provider.describe_chart(b"fake_image")

    assert meta is not None
    assert meta.chart_type == "pie"
    assert meta.title == "行业占比饼图"

    provider.unload()


def test_paddle_vl_local_ocr_unknown_chart_type():
    provider = PaddleVLProvider(model_client=None)
    provider.has_paddle = True

    fake_lines = _make_ocr_lines(
        ("2024年度报告", 0.95),
        ("数据来源: Wind", 0.88),
    )

    with patch.object(provider, "_run_ocr", return_value=fake_lines):
        meta = provider.describe_chart(b"fake_image")

    assert meta is not None
    assert meta.chart_type == "unknown"
    assert meta.title == "2024年度报告"

    provider.unload()


def test_paddle_vl_local_ocr_no_text():
    provider = PaddleVLProvider(model_client=None)
    provider.has_paddle = True

    with patch.object(provider, "_run_ocr", return_value=[]):
        meta = provider.describe_chart(b"fake_image")

    assert meta is not None
    assert meta.chart_type == "unknown"
    assert meta.title == "Chart"
    assert "no text detected" in meta.description
    assert meta.data_points == []

    provider.unload()


def test_paddle_vl_local_ocr_empty_lines():
    provider = PaddleVLProvider(model_client=None)
    provider.has_paddle = True

    fake_lines = _make_ocr_lines(("  ", 0.5), ("", 0.3))

    with patch.object(provider, "_run_ocr", return_value=fake_lines):
        meta = provider.describe_chart(b"fake_image")

    assert meta is not None
    assert meta.chart_type == "unknown"
    assert meta.title == "Chart"
    assert meta.data_points == []

    provider.unload()


def test_paddle_vl_mermaid_flow_keywords():
    provider = PaddleVLProvider(model_client=None)
    provider.has_paddle = True

    fake_lines = _make_ocr_lines(
        ("业务流程图", 0.95),
        ("步骤1 → 步骤2", 0.90),
    )

    with patch.object(provider, "_run_ocr", return_value=fake_lines):
        candidates = provider.diagram_to_mermaid_candidates(b"fake_image")

    assert len(candidates) == 1
    assert "graph TD" in candidates[0]
    assert "业务流程图" in candidates[0]

    provider.unload()


def test_paddle_vl_mermaid_no_flow_keywords():
    provider = PaddleVLProvider(model_client=None)
    provider.has_paddle = True

    fake_lines = _make_ocr_lines(
        ("营收柱状图", 0.95),
        ("Q1: 100", 0.90),
    )

    with patch.object(provider, "_run_ocr", return_value=fake_lines):
        candidates = provider.diagram_to_mermaid_candidates(b"fake_image")

    assert candidates == []

    provider.unload()


def test_paddle_vl_mermaid_no_text():
    provider = PaddleVLProvider(model_client=None)
    provider.has_paddle = True

    with patch.object(provider, "_run_ocr", return_value=[]):
        candidates = provider.diagram_to_mermaid_candidates(b"fake_image")

    assert candidates == []

    provider.unload()


def test_paddle_vl_unload_releases_ocr_engine():
    provider = PaddleVLProvider(model_client=None)
    provider.has_paddle = True

    mock_engine = MagicMock()
    provider._ocr_engine = mock_engine

    provider.unload()

    mock_engine.unload.assert_called_once()
    assert provider._ocr_engine is None


def test_paddle_vl_ocr_failure_graceful():
    provider = PaddleVLProvider(model_client=None)
    provider.has_paddle = True

    with patch.object(provider, "_run_ocr", return_value=[]):
        meta = provider.describe_chart(b"fake_image")

    assert meta is not None
    assert meta.chart_type == "unknown"
    assert "no text detected" in meta.description

    provider.unload()
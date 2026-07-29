from unittest.mock import MagicMock

from finreportparser.types import ChartMeta
from finreportparser.vlm.base import BaseVLMProvider
from finreportparser.vlm.chart_understanding import understand_chart


def test_understand_chart_with_provider():
    provider = MagicMock(spec=BaseVLMProvider)
    expected_meta = ChartMeta(
        chart_type="bar",
        description="A bar chart showing revenue.",
        title="Revenue 2023",
        data_points=[{"year": 2023, "revenue": 100}],
    )
    provider.describe_chart.return_value = expected_meta

    result = understand_chart(b"fake_image_bytes", provider)

    assert result == expected_meta
    assert result.chart_type == "bar"
    assert result.title == "Revenue 2023"
    provider.describe_chart.assert_called_once_with(b"fake_image_bytes")


def test_understand_chart_no_provider():
    result = understand_chart(b"fake_image_bytes", None)

    assert result.chart_type == "unknown"
    assert "skipped" in result.description.lower()
    assert result.title is None
    assert result.data_points is None


def test_understand_chart_provider_returns_none():
    provider = MagicMock(spec=BaseVLMProvider)
    provider.describe_chart.return_value = None
    provider.classify_chart.return_value = None

    result = understand_chart(b"fake_image_bytes", provider)

    assert result.chart_type == "unknown"
    assert "failed" in result.description.lower() or "unavailable" in result.description.lower()
    assert result.title is None
    assert result.data_points is None


def test_understand_chart_provider_raises_exception():
    provider = MagicMock(spec=BaseVLMProvider)
    provider.describe_chart.side_effect = Exception("VLM Error")
    provider.classify_chart.return_value = None

    result = understand_chart(b"fake_image_bytes", provider)

    assert result.chart_type == "unknown"
    assert "failed" in result.description.lower() or "unavailable" in result.description.lower()
    assert result.title is None
    assert result.data_points is None

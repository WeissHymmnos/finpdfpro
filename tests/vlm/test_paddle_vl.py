import pytest
from unittest.mock import MagicMock
from finreportparser.vlm.paddle_vl import PaddleVLProvider
from finreportparser.types import ChartMeta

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
    
    chart_meta = provider.describe_chart(b"fake_image")
    assert chart_meta is not None
    assert chart_meta.chart_type == "unknown"
    assert chart_meta.title == "Paddle Chart"
    
    mermaid = provider.diagram_to_mermaid_candidates(b"fake_image")
    assert mermaid == []
    
    provider.unload()

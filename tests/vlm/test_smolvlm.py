import pytest
from unittest.mock import MagicMock
from finreportparser.vlm.smolvlm import SmolVlmProvider
from finreportparser.types import ChartMeta

def test_smolvlm_provider_no_backend():
    provider = SmolVlmProvider(model_client=None)
    
    chart_meta = provider.describe_chart(b"fake_image")
    assert chart_meta is not None
    assert chart_meta.chart_type == "unknown"
    assert "unavailable" in chart_meta.description
    
    mermaid = provider.diagram_to_mermaid_candidates(b"fake_image")
    assert mermaid == []
    
    provider.unload()

def test_smolvlm_provider_with_mock_backend():
    mock_client = MagicMock()
    mock_client.describe_chart.return_value = ChartMeta(
        chart_type="line",
        title="Mock SmolVLM Chart",
        description="Mock description",
        data_points=[]
    )
    mock_client.diagram_to_mermaid_candidates.return_value = ["graph LR;\n    A-->B;"]
    
    provider = SmolVlmProvider(model_client=mock_client)
    
    chart_meta = provider.describe_chart(b"fake_image")
    assert chart_meta is not None
    assert chart_meta.chart_type == "line"
    assert chart_meta.title == "Mock SmolVLM Chart"
    
    mermaid = provider.diagram_to_mermaid_candidates(b"fake_image")
    assert mermaid == ["graph LR;\n    A-->B;"]
    
    provider.unload()
    mock_client.unload.assert_called_once()

def test_smolvlm_provider_with_mock_backend_no_methods():
    mock_client = MagicMock(spec=[])
    
    provider = SmolVlmProvider(model_client=mock_client)
    
    chart_meta = provider.describe_chart(b"fake_image")
    assert chart_meta is not None
    assert chart_meta.chart_type == "unknown"
    assert chart_meta.title == "SmolVLM Chart"
    
    mermaid = provider.diagram_to_mermaid_candidates(b"fake_image")
    assert mermaid == []
    
    provider.unload()

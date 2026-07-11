import pytest
import httpx
from unittest.mock import patch, MagicMock
from finreportparser.vlm.llamacpp_http import LlamaCppHttpProvider, sanitize_text

def test_sanitize_text():
    text = "Hello \u0250 world “smart” ‘quotes’"
    sanitized = sanitize_text(text)
    assert sanitized == 'Hello  world "smart" \'quotes\''

@patch("finreportparser.vlm.llamacpp_http.httpx.Client")
def test_llamacpp_http_provider_describe_chart(mock_client_class):
    mock_client = MagicMock()
    mock_client_class.return_value = mock_client
    
    mock_response = MagicMock()
    mock_response.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": '{"chart_type": "bar", "title": "Test", "description": "Desc", "data_points": []}'
                }
            }
        ]
    }
    mock_response.raise_for_status.return_value = None
    mock_client.post.return_value = mock_response
    
    provider = LlamaCppHttpProvider()
    result = provider.describe_chart(b"dummy")
    
    assert result is not None
    assert result.chart_type == "bar"
    assert result.title == "Test"
    assert result.description == "Desc"

@patch("finreportparser.vlm.llamacpp_http.httpx.Client")
def test_llamacpp_http_provider_retry_on_500(mock_client_class):
    mock_client = MagicMock()
    mock_client_class.return_value = mock_client
    
    error_response = MagicMock()
    error_response.status_code = 500
    
    success_response = MagicMock()
    success_response.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": '{"chart_type": "bar", "title": "Test", "description": "Desc", "data_points": []}'
                }
            }
        ]
    }
    success_response.raise_for_status.return_value = None
    
    mock_client.post.side_effect = [
        httpx.HTTPStatusError("500", request=MagicMock(), response=error_response),
        success_response
    ]
    
    provider = LlamaCppHttpProvider()
    result = provider.describe_chart(b"dummy")
    
    assert result is not None
    assert mock_client.post.call_count == 2

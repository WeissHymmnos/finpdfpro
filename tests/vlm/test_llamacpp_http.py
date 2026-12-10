"""Mock tests for LlamaCppHttpProvider.

All tests mock the httpx client to avoid requiring a running llama-server.
"""

from unittest.mock import MagicMock, patch

import httpx

from finreportparser.vlm.llamacpp_http import LlamaCppHttpProvider, sanitize_text


def test_sanitize_text():
    text = "Hello \u0250 world \u201csmart\u201d \u2018quotes\u2019"
    sanitized = sanitize_text(text)
    assert sanitized == "Hello  world \"smart\" 'quotes'"


@patch("finreportparser.vlm.llamacpp_http.httpx.Client")
def test_describe_chart_success(mock_client_class):
    mock_client = MagicMock()
    mock_client_class.return_value = mock_client

    mock_response = MagicMock()
    mock_response.json.return_value = {
        "choices": [
            {"message": {"content": '{"chart_type": "bar", "title": "Test", "description": "Desc", "data_points": []}'}}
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
def test_describe_chart_retry_on_500(mock_client_class):
    mock_client = MagicMock()
    mock_client_class.return_value = mock_client

    error_response = MagicMock()
    error_response.status_code = 500

    success_response = MagicMock()
    success_response.json.return_value = {
        "choices": [
            {"message": {"content": '{"chart_type": "bar", "title": "Test", "description": "Desc", "data_points": []}'}}
        ]
    }
    success_response.raise_for_status.return_value = None

    mock_client.post.side_effect = [
        httpx.HTTPStatusError("500", request=MagicMock(), response=error_response),
        success_response,
    ]

    provider = LlamaCppHttpProvider()
    result = provider.describe_chart(b"dummy")

    assert result is not None
    assert mock_client.post.call_count == 2


@patch("finreportparser.vlm.llamacpp_http.httpx.Client")
def test_describe_chart_returns_none_on_non_500_error(mock_client_class):
    mock_client = MagicMock()
    mock_client_class.return_value = mock_client

    error_response = MagicMock()
    error_response.status_code = 404

    mock_client.post.side_effect = [
        httpx.HTTPStatusError("404", request=MagicMock(), response=error_response),
    ]

    provider = LlamaCppHttpProvider()
    result = provider.describe_chart(b"dummy")

    assert result is None
    assert mock_client.post.call_count == 1


@patch("finreportparser.vlm.llamacpp_http.httpx.Client")
def test_describe_chart_returns_none_on_json_parse_error(mock_client_class):
    mock_client = MagicMock()
    mock_client_class.return_value = mock_client

    mock_response = MagicMock()
    mock_response.json.return_value = {"choices": [{"message": {"content": "not valid json{"}}]}
    mock_response.raise_for_status.return_value = None
    mock_client.post.return_value = mock_response

    provider = LlamaCppHttpProvider()
    result = provider.describe_chart(b"dummy")

    assert result is None


@patch("finreportparser.vlm.llamacpp_http.httpx.Client")
def test_diagram_to_mermaid_with_code_block(mock_client_class):
    mock_client = MagicMock()
    mock_client_class.return_value = mock_client

    mermaid_code = "graph TD;\n    A-->B;\n    B-->C;"
    mock_response = MagicMock()
    mock_response.json.return_value = {"choices": [{"message": {"content": f"```mermaid\n{mermaid_code}\n```"}}]}
    mock_response.raise_for_status.return_value = None
    mock_client.post.return_value = mock_response

    provider = LlamaCppHttpProvider()
    result = provider.diagram_to_mermaid_candidates(b"dummy")

    assert len(result) == 1
    assert result[0] == mermaid_code


@patch("finreportparser.vlm.llamacpp_http.httpx.Client")
def test_diagram_to_mermaid_raw_text_no_code_block(mock_client_class):
    mock_client = MagicMock()
    mock_client_class.return_value = mock_client

    raw_mermaid = "graph LR;\n    X-->Y;"
    mock_response = MagicMock()
    mock_response.json.return_value = {"choices": [{"message": {"content": raw_mermaid}}]}
    mock_response.raise_for_status.return_value = None
    mock_client.post.return_value = mock_response

    provider = LlamaCppHttpProvider()
    result = provider.diagram_to_mermaid_candidates(b"dummy")

    assert len(result) == 1
    assert result[0] == raw_mermaid.strip()


@patch("finreportparser.vlm.llamacpp_http.httpx.Client")
def test_diagram_to_mermaid_returns_empty_on_error(mock_client_class):
    mock_client = MagicMock()
    mock_client_class.return_value = mock_client

    mock_client.post.side_effect = httpx.ConnectError("no connection")

    provider = LlamaCppHttpProvider()
    result = provider.diagram_to_mermaid_candidates(b"dummy")

    assert result == []


@patch("finreportparser.vlm.llamacpp_http.httpx.Client")
def test_unload_closes_client(mock_client_class):
    mock_client = MagicMock()
    mock_client_class.return_value = mock_client

    provider = LlamaCppHttpProvider()
    provider.unload()

    mock_client.close.assert_called_once()


@patch("finreportparser.vlm.llamacpp_http.httpx.Client")
def test_custom_base_url(mock_client_class):
    mock_client = MagicMock()
    mock_client_class.return_value = mock_client

    mock_response = MagicMock()
    mock_response.json.return_value = {
        "choices": [{"message": {"content": '{"chart_type": "pie", "title": "T", "description": "D"}'}}]
    }
    mock_response.raise_for_status.return_value = None
    mock_client.post.return_value = mock_response

    provider = LlamaCppHttpProvider(base_url="http://192.168.1.100:9090")
    provider.describe_chart(b"dummy")

    call_url = mock_client.post.call_args[0][0]
    assert "192.168.1.100" in call_url
    assert "9090" in call_url


@patch("finreportparser.vlm.llamacpp_http.httpx.Client")
def test_png_payload_uses_png_mime_and_normalized_url(mock_client_class):
    mock_client = mock_client_class.return_value
    mock_client.post.return_value.json.return_value = {"choices": [{"message": {"content": "ok"}}]}
    provider = LlamaCppHttpProvider(base_url="http://127.0.0.1:8080/")
    provider._call_api(b"\x89PNG\r\n\x1a\nimage-data", "describe")
    assert mock_client.post.call_args.args[0] == "http://127.0.0.1:8080/v1/chat/completions"
    payload = mock_client.post.call_args.kwargs["json"]
    assert payload["messages"][0]["content"][0]["image_url"]["url"].startswith("data:image/png;base64,")

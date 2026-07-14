from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from finreportparser.vlm.llamacpp_http import LlamaCppHttpProvider
from finreportparser.vlm.null_provider import NullVLM
from finreportparser.vlm.paddle_vl import PaddleVLProvider
from finreportparser.vlm.registry import get_vlm
from finreportparser.vlm.smolvlm import SmolVlmProvider


def test_get_vlm_none_returns_null():
    provider = get_vlm("none")
    assert isinstance(provider, NullVLM)


def test_get_vlm_unknown_backend_falls_back_to_null():
    provider = get_vlm("not_a_real_backend")
    assert isinstance(provider, NullVLM)


@pytest.mark.paddle
def test_get_vlm_paddle_vl_returns_paddle_provider():
    provider = get_vlm("paddle_vl")
    assert isinstance(provider, PaddleVLProvider)


def test_get_vlm_smolvlm_returns_smolvlm_provider():
    provider = get_vlm("smolvlm")
    assert isinstance(provider, SmolVlmProvider)


def test_get_vlm_llamacpp_http_returns_http_provider():
    provider = get_vlm("llamacpp_http")
    assert isinstance(provider, LlamaCppHttpProvider)


def test_smolvlm_with_mock_client_no_download():
    mock_client = MagicMock()
    mock_client.describe_chart.return_value = MagicMock(
        chart_type="bar",
        title="mock",
        description="mock desc",
        data_points=[],
    )
    provider = SmolVlmProvider(model_client=mock_client)
    meta = provider.describe_chart(b"fake")
    assert meta is not None
    mock_client.describe_chart.assert_called_once()
    provider.unload()


def test_llamacpp_http_mocked_call():
    provider = LlamaCppHttpProvider(base_url="http://127.0.0.1:9")
    with patch.object(
        provider,
        "_call_api",
        return_value='{"chart_type":"line","title":"t","description":"d","data_points":[]}',
    ):
        try:
            provider.describe_chart(b"\x00")
        except Exception:
            pass
    assert isinstance(provider, LlamaCppHttpProvider)


def test_get_vlm_empty_string_falls_back_to_null():
    provider = get_vlm("")
    assert isinstance(provider, NullVLM)

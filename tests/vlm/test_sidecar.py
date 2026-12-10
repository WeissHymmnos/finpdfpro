"""Mock tests for LlamaServerManager sidecar lifecycle.

The ``llama-server`` binary is not available in CI/dev environments, so all
tests use ``unittest.mock`` to exercise the lifecycle without a real process.
If the binary becomes available, a real end-to-end test (marked ``slow``)
can be added — see the bottom of this file.
"""

import subprocess
from unittest.mock import MagicMock, patch

import pytest

from finreportparser.vlm.sidecar import LlamaServerManager

# ── start / stop happy path ─────────────────────────────────────────


@patch("subprocess.Popen")
@patch("urllib.request.urlopen")
def test_start_stop_happy_path(mock_urlopen, mock_popen):
    mock_response = MagicMock()
    mock_response.status = 200
    mock_urlopen.return_value.__enter__.return_value = mock_response

    mock_process = MagicMock()
    mock_process.poll.return_value = None
    mock_popen.return_value = mock_process

    manager = LlamaServerManager(model_path="dummy.gguf", port=8080)
    manager.start()

    mock_popen.assert_called_once()
    cmd = mock_popen.call_args[0][0]
    assert "llama-server" in cmd
    assert "-m" in cmd
    assert "dummy.gguf" in cmd
    assert "--no-mmproj-offload" in cmd
    assert "-ngl" in cmd
    assert "0" in cmd
    assert mock_popen.call_args.kwargs.get("stdout") != subprocess.PIPE
    assert mock_popen.call_args.kwargs.get("stderr") != subprocess.PIPE

    manager.stop()
    mock_process.terminate.assert_called_once()
    mock_process.wait.assert_called_once()


# ── idempotent start ────────────────────────────────────────────────


@patch("subprocess.Popen")
@patch("urllib.request.urlopen")
def test_double_start_is_idempotent(mock_urlopen, mock_popen):
    mock_response = MagicMock()
    mock_response.status = 200
    mock_urlopen.return_value.__enter__.return_value = mock_response

    mock_process = MagicMock()
    mock_process.poll.return_value = None
    mock_popen.return_value = mock_process

    manager = LlamaServerManager(model_path="dummy.gguf")
    manager.start()
    manager.start()  # second call should be a no-op

    mock_popen.assert_called_once()


# ── stop without start ──────────────────────────────────────────────


def test_stop_without_start_is_noop():
    manager = LlamaServerManager(model_path="dummy.gguf")
    manager.stop()  # should not raise
    assert manager.process is None


# ── premature process exit ──────────────────────────────────────────


@patch("subprocess.Popen")
def test_start_raises_on_premature_exit(mock_popen):
    mock_process = MagicMock()
    mock_process.poll.return_value = 1  # process already exited
    mock_process.returncode = 1
    mock_popen.return_value = mock_process

    manager = LlamaServerManager(model_path="dummy.gguf")
    with pytest.raises(RuntimeError, match="exited prematurely"):
        manager.start()
    assert manager.process is None
    mock_process.wait.assert_called_once()


# ── health check timeout ────────────────────────────────────────────


@patch("time.sleep")
@patch("time.monotonic")
@patch("subprocess.Popen")
@patch("urllib.request.urlopen")
def test_start_raises_on_health_timeout(mock_urlopen, mock_popen, mock_time, mock_sleep):
    mock_process = MagicMock()
    mock_process.poll.return_value = None
    mock_popen.return_value = mock_process

    # Simulate time progressing past the 30s timeout
    mock_time.side_effect = [0, 31]

    import urllib.error

    mock_urlopen.side_effect = urllib.error.URLError("no connection")

    manager = LlamaServerManager(model_path="dummy.gguf")
    with pytest.raises(TimeoutError, match="failed to become healthy"):
        manager.start()
    mock_process.terminate.assert_called_once()
    assert manager.process is None


# ── stop with kill fallback ─────────────────────────────────────────


@patch("subprocess.Popen")
@patch("urllib.request.urlopen")
def test_stop_kills_on_terminate_timeout(mock_urlopen, mock_popen):
    mock_response = MagicMock()
    mock_response.status = 200
    mock_urlopen.return_value.__enter__.return_value = mock_response

    mock_process = MagicMock()
    mock_process.poll.return_value = None
    mock_process.wait.side_effect = [subprocess.TimeoutExpired(cmd="llama-server", timeout=5), 0]
    mock_popen.return_value = mock_process

    manager = LlamaServerManager(model_path="dummy.gguf")
    manager.start()
    manager.stop()

    mock_process.terminate.assert_called_once()
    mock_process.kill.assert_called_once()
    assert mock_process.wait.call_count == 2
    assert manager.process is None


# ── custom host and port ────────────────────────────────────────────


@patch("subprocess.Popen")
@patch("urllib.request.urlopen")
def test_custom_host_and_port(mock_urlopen, mock_popen):
    mock_response = MagicMock()
    mock_response.status = 200
    mock_urlopen.return_value.__enter__.return_value = mock_response

    mock_process = MagicMock()
    mock_process.poll.return_value = None
    mock_popen.return_value = mock_process

    manager = LlamaServerManager(model_path="model.gguf", port=9999, host="0.0.0.0")
    manager.start()

    cmd = mock_popen.call_args[0][0]
    assert "9999" in cmd
    assert "0.0.0.0" in cmd

    manager.stop()


@patch("subprocess.Popen")
@patch("urllib.request.urlopen")
def test_health_probe_timeout_is_retried(mock_urlopen, mock_popen):
    mock_process = MagicMock()
    mock_process.poll.return_value = None
    mock_popen.return_value = mock_process
    response = MagicMock()
    response.__enter__.return_value.status = 200
    mock_urlopen.side_effect = [TimeoutError("probe timed out"), response]
    manager = LlamaServerManager(model_path="dummy.gguf")
    with patch("time.sleep"):
        manager.start()
    assert mock_urlopen.call_count == 2
    manager.stop()


@patch("subprocess.Popen")
def test_restart_after_server_exits(mock_popen):
    old_process = MagicMock()
    old_process.poll.return_value = 1
    manager = LlamaServerManager(model_path="dummy.gguf")
    manager.process = old_process
    with patch.object(manager, "_wait_for_health"):
        manager.start()
    old_process.wait.assert_called_once()
    mock_popen.assert_called_once()
    assert manager.process is mock_popen.return_value


# ── real llama-server (slow marker, skipped if binary missing) ──────


@pytest.mark.slow
def test_real_llama_server_if_available():
    """End-to-end test that starts a real llama-server if the binary exists.

    Automatically skipped when ``llama-server`` is not on PATH.
    """
    import shutil

    if not shutil.which("llama-server"):
        pytest.skip("llama-server binary not found on PATH")

    # If we get here, the binary exists — a real model path would be needed.
    # This test is a placeholder for when a model is available.
    pytest.skip("llama-server binary found but no model path configured")

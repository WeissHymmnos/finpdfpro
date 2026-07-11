import pytest
from unittest.mock import patch, MagicMock
from finreportparser.vlm.sidecar import LlamaServerManager

@patch("subprocess.Popen")
@patch("urllib.request.urlopen")
def test_llama_server_manager_start_stop(mock_urlopen, mock_popen):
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
    
    manager.stop()
    mock_process.terminate.assert_called_once()
    mock_process.wait.assert_called_once()

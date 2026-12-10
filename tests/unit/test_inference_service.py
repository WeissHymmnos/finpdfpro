"""IPC boundary regressions without loading any optional inference engines."""

import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock

import msgpack
import pytest

from finreportparser.ocr.base import OcrLine
from finreportparser.serve.client import InferenceClient, _recv_msg, _send_msg
from finreportparser.serve.protocol import MAX_MESSAGE_BYTES, TaskType
from finreportparser.serve.server import InferenceServer


def _receiving_socket(payload: bytes):
    sock = MagicMock()
    fragments = bytearray(payload)

    def receive(size):
        # Exercise short reads in both the prefix and message body.
        count = min(size, 2)
        result = bytes(fragments[:count])
        del fragments[:count]
        return result

    sock.recv.side_effect = receive
    sock.__enter__.return_value = sock
    return sock


def _frame(message):
    payload = msgpack.packb(message, use_bin_type=True)
    return struct.pack(">I", len(payload)) + payload


def test_protocol_round_trip_fragmented_binary_data():
    message = {"task": "ocr", "image": b"\x00\xff\x01"}
    sending = MagicMock()
    _send_msg(sending, message)
    wire = b"".join(call.args[0] for call in sending.sendall.call_args_list)
    assert _recv_msg(_receiving_socket(wire)) == message


@pytest.mark.parametrize("wire", [b"", b"\x00\x00", struct.pack(">I", 4) + b"\x81"])
def test_truncated_frames_raise_connection_error(wire):
    with pytest.raises(ConnectionError, match="complete IPC"):
        _recv_msg(_receiving_socket(wire))


@pytest.mark.parametrize("length", [0, MAX_MESSAGE_BYTES + 1, 2**32 - 1])
def test_invalid_lengths_are_rejected_before_body_read(length):
    sock = _receiving_socket(struct.pack(">I", length))
    with pytest.raises(ValueError, match="length"):
        _recv_msg(sock)
    assert sock.recv.call_count == 2


def test_non_object_message_rejected():
    with pytest.raises(ValueError, match="object"):
        _recv_msg(_receiving_socket(_frame(["ocr"])))


def test_oversized_outgoing_message_rejected(monkeypatch):
    monkeypatch.setattr("finreportparser.serve.client.MAX_MESSAGE_BYTES", 8)
    sock = MagicMock()
    with pytest.raises(ValueError, match="exceeds"):
        _send_msg(sock, {"image": b"long payload"})
    sock.sendall.assert_not_called()


@pytest.mark.parametrize(
    ("response", "error", "match"),
    [
        ({"ok": False, "error": "engine unavailable"}, RuntimeError, "engine unavailable"),
        ({"result": []}, ValueError, "boolean"),
        ({"ok": "false", "result": []}, ValueError, "boolean"),
    ],
)
def test_client_surfaces_failed_or_malformed_responses(tmp_path, monkeypatch, response, error, match):
    sock = _receiving_socket(_frame(response))
    monkeypatch.setattr("finreportparser.serve.client.socket.socket", lambda *args: sock)
    with pytest.raises(error, match=match):
        InferenceClient(tmp_path / "inference.sock", timeout=7).request(TaskType.OCR, b"image")
    sock.settimeout.assert_called_once_with(7)


def test_server_never_removes_regular_file_or_symlink(tmp_path):
    target = tmp_path / "keep.txt"
    target.write_text("valuable contents")
    link = tmp_path / "inference.sock"
    link.symlink_to(target)
    for path in (target, link):
        with pytest.raises(FileExistsError, match="non-socket"):
            InferenceServer(path, MagicMock()).serve_forever()
    assert target.read_text() == "valuable contents"
    assert link.is_symlink()


def test_server_rejects_image_paths_before_calling_engine(tmp_path):
    server = InferenceServer(tmp_path / "inference.sock", MagicMock())
    server._get_ocr = MagicMock()
    response = server._handle_request({"task": "ocr", "image": "/etc/passwd"})
    assert response["ok"] is False
    assert "bytes" in response["error"]
    server._get_ocr.assert_not_called()


def test_shared_engine_is_not_called_concurrently(tmp_path):
    server = InferenceServer(tmp_path / "inference.sock", MagicMock())
    calls = threading.Lock()
    state = {"active": 0, "peak": 0}

    def predict(image):
        with calls:
            state["active"] += 1
            state["peak"] = max(state["peak"], state["active"])
        time.sleep(0.01)
        with calls:
            state["active"] -= 1
        return [OcrLine(text="ok", confidence=1)]

    server._ocr = MagicMock(predict=predict)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: server._handle_request({"task": "ocr", "image": b"png"}), range(4)))
    assert all(response["ok"] for response in results)
    assert state["peak"] == 1


def test_structure_bounding_boxes_survive_ipc_round_trip(tmp_path):
    from finreportparser.types import BBox, TableExtract

    table = TableExtract(gfm="| a | b |", bbox=BBox(x0=1, y0=2, x1=3, y1=4), html="<table></table>")
    server = InferenceServer(tmp_path / "inference.sock", MagicMock())
    server._structure = MagicMock()
    server._structure.extract_tables.return_value = [table]
    response = server._handle_request({"task": "structure", "image": b"png"})
    sending = MagicMock()
    _send_msg(sending, response)
    wire = b"".join(call.args[0] for call in sending.sendall.call_args_list)
    decoded = _recv_msg(_receiving_socket(wire))
    result = TableExtract.model_validate(decoded["result"][0])
    assert result.bbox == table.bbox
    assert result.html == table.html


def test_server_client_lifecycle(tmp_path):
    socket_path = tmp_path / "ipc"
    server = InferenceServer(socket_path, MagicMock())
    server._ocr = MagicMock()
    server._ocr.predict.return_value = [OcrLine(text="云端测试", confidence=0.95)]
    ready = threading.Event()
    with ThreadPoolExecutor(max_workers=1) as pool:
        serving = pool.submit(server.serve_forever, ready)
        try:
            assert ready.wait(timeout=3), "server did not become ready"
            assert socket_path.stat().st_mode & 0o777 == 0o600
            response = InferenceClient(socket_path, timeout=3).request(TaskType.OCR, b"png")
            assert response["result"][0]["text"] == "云端测试"
        finally:
            server.stop()
        serving.result(timeout=3)
    assert not socket_path.exists()


def test_live_socket_is_not_replaced(tmp_path):
    import socket

    socket_path = tmp_path / "ipc"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(socket_path))
        listener.listen(1)
        inode = socket_path.stat().st_ino
        with pytest.raises(FileExistsError, match="already listening"):
            InferenceServer(socket_path, MagicMock()).serve_forever()
        assert socket_path.stat().st_ino == inode


def test_stale_socket_can_be_removed(tmp_path):
    import socket

    socket_path = tmp_path / "ipc"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stale:
        stale.bind(str(socket_path))
    server = InferenceServer(socket_path, MagicMock())
    server._remove_stale_socket()
    assert not socket_path.exists()

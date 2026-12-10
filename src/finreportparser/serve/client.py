"""Lightweight client for inference server (zero model loading)."""

import socket
import struct
from pathlib import Path
from typing import Any

import msgpack

from finreportparser.serve.protocol import MAX_MESSAGE_BYTES, REQUEST_TIMEOUT, TaskType, make_request


def _send_msg(sock: socket.socket, msg_dict: dict) -> None:
    packed = msgpack.packb(msg_dict, use_bin_type=True)
    if len(packed) > MAX_MESSAGE_BYTES:
        raise ValueError(f"IPC message exceeds {MAX_MESSAGE_BYTES} bytes")
    # 4-byte length prefix
    sock.sendall(struct.pack(">I", len(packed)))
    sock.sendall(packed)


def _recv_msg(sock: socket.socket) -> dict:
    # read 4-byte length
    raw_msglen = _recvall(sock, 4)
    msglen = struct.unpack(">I", raw_msglen)[0]
    if not 0 < msglen <= MAX_MESSAGE_BYTES:
        raise ValueError(f"Invalid IPC message length: {msglen}")
    # read the message data
    data = _recvall(sock, msglen)
    message = msgpack.unpackb(data, raw=False)
    if not isinstance(message, dict):
        raise ValueError("IPC message must be an object")
    return message


def _recvall(sock: socket.socket, n: int) -> bytes:
    data = bytearray()
    while len(data) < n:
        packet = sock.recv(n - len(data))
        if not packet:
            raise ConnectionError("Connection closed before the complete IPC message arrived")
        data.extend(packet)
    return bytes(data)


class InferenceClient:
    def __init__(self, socket_path: Path, *, timeout: float = REQUEST_TIMEOUT):
        self.socket_path = socket_path
        self.timeout = timeout

    def request(self, task: TaskType, image_png: bytes, **params: Any) -> dict:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(self.timeout)
            s.connect(str(self.socket_path))
            req = make_request(task, image_png, params=params)
            _send_msg(s, req)
            resp = _recv_msg(s)
            if not isinstance(resp.get("ok"), bool):
                raise ValueError("Invalid inference response: missing boolean 'ok'")
            if not resp["ok"]:
                raise RuntimeError(f"Inference {task.value} failed: {resp.get('error') or 'unknown error'}")
            return resp

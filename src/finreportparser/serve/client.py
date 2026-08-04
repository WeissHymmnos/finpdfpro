"""Lightweight client for inference server (zero model loading)."""
import socket
import struct
import msgpack
from pathlib import Path
from typing import Any

from finreportparser.serve.protocol import make_request, TaskType

def _send_msg(sock: socket.socket, msg_dict: dict) -> None:
    packed = msgpack.packb(msg_dict, use_bin_type=True)
    # 4-byte length prefix
    sock.sendall(struct.pack(">I", len(packed)))
    sock.sendall(packed)

def _recv_msg(sock: socket.socket) -> dict:
    # read 4-byte length
    raw_msglen = _recvall(sock, 4)
    if not raw_msglen:
        raise ConnectionError("Connection closed unexpectedly.")
    msglen = struct.unpack(">I", raw_msglen)[0]
    # read the message data
    data = _recvall(sock, msglen)
    if not data:
        raise ConnectionError("Connection closed unexpectedly.")
    return msgpack.unpackb(data, raw=False)

def _recvall(sock: socket.socket, n: int) -> bytes:
    data = bytearray()
    while len(data) < n:
        packet = sock.recv(n - len(data))
        if not packet:
            return None
        data.extend(packet)
    return bytes(data)

class InferenceClient:
    def __init__(self, socket_path: Path):
        self.socket_path = socket_path

    def request(self, task: TaskType, image_png: bytes, **params: Any) -> dict:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.connect(str(self.socket_path))
            req = make_request(task, image_png, params=params)
            _send_msg(s, req)
            resp = _recv_msg(s)
            return resp

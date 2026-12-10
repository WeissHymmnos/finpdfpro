"""IPC protocol for inference service (Unix socket + msgpack)."""

from __future__ import annotations

from enum import Enum
from typing import Any

MAX_MESSAGE_BYTES = 64 * 1024 * 1024
REQUEST_TIMEOUT = 300.0


class TaskType(str, Enum):
    OCR = "ocr"
    STRUCTURE = "structure"
    VLM_CHART = "vlm_chart"
    FORMULA = "formula"


def make_request(
    task: TaskType,
    image_png: bytes,
    *,
    page_num: int = 0,
    params: dict[str, Any] | None = None,
) -> dict:
    return {
        "task": task.value,
        "image": image_png,
        "page": page_num,
        "params": params or {},
    }


def make_response(
    ok: bool,
    result: Any = None,
    error: str | None = None,
) -> dict:
    return {"ok": ok, "result": result, "error": error}

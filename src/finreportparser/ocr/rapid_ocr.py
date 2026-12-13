"""Small on-device OCR backend: RapidOCR (PP-OCR ONNX, ~15 MB models).

Balanced profile uses this instead of the much heavier PaddleOCR stack: it
runs on CPU with onnxruntime, needs no GPU, and keeps the OCR cost bounded to
pages the router marks as weak/scanned.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
from PIL import Image

from finreportparser.ocr.base import OcrEngine, OcrLine

logger = logging.getLogger(__name__)

_MIN_CONFIDENCE = 0.25


def _to_quad(box: object) -> list[list[float]] | None:
    if box is None:
        return None
    try:
        arr = np.asarray(box, dtype=float)
    except (TypeError, ValueError):
        return None
    if arr.ndim == 2 and arr.shape[0] >= 4 and arr.shape[1] >= 2:
        return [[float(p[0]), float(p[1])] for p in arr[:4]]
    if arr.ndim == 1 and arr.size >= 4:
        x0, y0, x1, y1 = map(float, arr[:4])
        return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    return None


def parse_rapidocr_result(result: object) -> list[OcrLine]:
    """Parse ``[[box, text, score], ...]`` from either RapidOCR release."""
    if isinstance(result, tuple):  # (result, elapse)
        result = result[0] if result else None
    if not isinstance(result, (list, tuple)) or not result:
        return []
    lines: list[OcrLine] = []
    for item in result:
        try:
            box, text, score = item[0], item[1], item[2] if len(item) > 2 else 1.0
        except (TypeError, IndexError, KeyError):
            continue
        text = str(text or "").strip()
        if not text:
            continue
        try:
            confidence = float(score)
        except (TypeError, ValueError):
            confidence = 1.0
        if confidence < _MIN_CONFIDENCE:
            continue
        lines.append(OcrLine(text=text, confidence=confidence, bbox=_to_quad(box)))
    return lines


class RapidOcrEngine(OcrEngine):
    """Lazy RapidOCR wrapper; imports/models load only on first OCR page."""

    estimated_ram_gb: float = 0.25

    def __init__(self) -> None:
        self._engine = None

    def _ensure_engine(self):
        if self._engine is None:
            from rapidocr_onnxruntime import RapidOCR

            self._engine = RapidOCR()
        return self._engine

    def predict(self, image: bytes | Path | Image.Image) -> list[OcrLine]:
        try:
            engine = self._ensure_engine()
            payload: object = image
            if isinstance(image, Image.Image):
                payload = np.asarray(image.convert("RGB"))
            result = engine(payload)
        except ImportError as e:
            raise ImportError(
                "RapidOCR is not installed. Install the small balanced OCR backend with:\nuv sync --extra rapidocr"
            ) from e
        except Exception as e:  # bad image / model init failure: page stays text-only
            logger.warning("RapidOCR failed: %s", e)
            return []
        return parse_rapidocr_result(result)

    def unload(self) -> None:
        # Do not call gc.collect() here: onnxruntime can segfault while the
        # interpreter is finalizing RapidOCR's C++ sessions in test runners.
        self._engine = None

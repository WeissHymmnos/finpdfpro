import gc
import io
import logging
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from finreportparser.ocr.base import OcrEngine, OcrLine

logger = logging.getLogger(__name__)

# Drop very low-confidence detections (noise / false positives)
_MIN_CONFIDENCE = 0.25


def _get_field(obj: Any, *keys: str, default: Any = None) -> Any:
    """Read a field from dict / Mapping / attribute-style OCRResult."""
    for key in keys:
        if isinstance(obj, dict) and key in obj:
            return obj[key]
        if hasattr(obj, key):
            val = getattr(obj, key)
            if val is not None:
                return val
        getter = getattr(obj, "get", None)
        if callable(getter):
            try:
                val = getter(key)
                if val is not None:
                    return val
            except Exception:
                pass
    return default


def _to_quad(box) -> list[list[float]] | None:
    """Normalize a bbox to a 4-point quad [[x,y], ...], or None if unusable."""
    if box is None:
        return None
    try:
        arr = np.asarray(box, dtype=float)
    except (TypeError, ValueError):
        return None
    if arr.size == 0:
        return None
    if arr.ndim == 2 and arr.shape[0] >= 4 and arr.shape[1] >= 2:
        quad = [[float(p[0]), float(p[1])] for p in arr[:4]]
    elif arr.ndim == 1 and arr.shape[0] >= 4:
        x0, y0, x1, y1 = map(float, arr[:4])
        quad = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    else:
        return None
    xs = [p[0] for p in quad]
    ys = [p[1] for p in quad]
    # Degenerate / missing geometry → treat as no bbox
    if max(xs) - min(xs) < 1e-3 and max(ys) - min(ys) < 1e-3:
        return None
    return quad


def _lines_from_rec_fields(page: Any) -> list[OcrLine]:
    """Build OcrLines from PaddleOCR 3.x rec_texts / rec_scores / polys fields."""
    texts = _get_field(page, "rec_texts", "texts")
    if texts is None:
        return []
    scores = _get_field(page, "rec_scores", "scores") or [1.0] * len(texts)
    polys = _get_field(page, "rec_polys", "dt_polys", "rec_boxes", "boxes") or []
    lines: list[OcrLine] = []
    for i, text in enumerate(texts):
        if not text or not str(text).strip():
            continue
        conf = float(scores[i]) if i < len(scores) else 1.0
        if conf < _MIN_CONFIDENCE:
            continue
        poly = polys[i] if i < len(polys) else None
        lines.append(
            OcrLine(
                text=str(text).strip(),
                confidence=conf,
                bbox=_to_quad(poly),
            )
        )
    return lines


def _parse_ocr_result(result) -> list[OcrLine]:
    """Parse both PaddleOCR 2.x and 3.x result layouts into OcrLine list."""
    lines: list[OcrLine] = []
    if not result:
        return lines

    # PaddleOCR 3.x may return list[OCRResult|dict] — one entry per input image
    pages: list[Any]
    if isinstance(result, list):
        pages = result
    else:
        pages = [result]

    for page in pages:
        if page is None:
            continue
        # 3.x structured fields
        rec_lines = _lines_from_rec_fields(page)
        if rec_lines:
            lines.extend(rec_lines)
            continue

        # 2.x nested: page is list of [bbox, (text, conf)]
        page_lines = page
        if not page_lines or not isinstance(page_lines, (list, tuple)):
            continue
        # Sometimes 2.x wraps one more list level
        sample = page_lines[0] if page_lines else None
        if sample is not None and isinstance(sample, (list, tuple)) and len(sample) == 2:
            # check if sample is [bbox, (text, conf)] vs list of lines
            if (
                isinstance(sample[1], (list, tuple))
                and len(sample[1]) == 2
                and not isinstance(sample[1][0], (list, tuple))
            ):
                iterable = page_lines
            elif isinstance(sample[0], (list, tuple)):
                # page_lines is already lines
                iterable = page_lines
            else:
                iterable = page_lines
        else:
            iterable = page_lines

        for line in iterable:
            try:
                bbox, payload = line
                if isinstance(payload, (list, tuple)) and len(payload) >= 2:
                    text, confidence = payload[0], payload[1]
                else:
                    continue
                if not text or not str(text).strip():
                    continue
                conf = float(confidence)
                if conf < _MIN_CONFIDENCE:
                    continue
                lines.append(
                    OcrLine(
                        text=str(text).strip(),
                        confidence=conf,
                        bbox=_to_quad(bbox),
                    )
                )
            except (TypeError, ValueError, IndexError):
                continue
    return lines


class PaddleOcrEngine(OcrEngine):
    def __init__(self, lang: str = "ch", cpu_threads: int = 4, enable_hpi: bool = False):
        self.lang = lang
        self.cpu_threads = cpu_threads
        self.enable_hpi = enable_hpi
        self._engine = None
        self._ensure_engine()

    def _ensure_engine(self):
        if self._engine is not None:
            return

        try:
            from paddleocr import PaddleOCR
        except ImportError as e:
            raise ImportError(
                "PaddleOCR is not installed. Please install it using:\n"
                "uv pip install paddlepaddle==3.2.0 paddleocr\n"
                "Note: Use CPU version for ThinkPad compatibility."
            ) from e

        # PaddleOCR 3.x uses different kwargs than 2.x — try modern first, then legacy.
        attempts = [
            {
                "lang": self.lang,
                "use_doc_orientation_classify": False,
                "use_doc_unwarping": False,
                "use_textline_orientation": True,
            },
            {"lang": self.lang},
            {
                "use_angle_cls": True,
                "lang": self.lang,
                "use_gpu": False,
                "cpu_threads": self.cpu_threads,
                "show_log": False,
            },
            {
                "use_angle_cls": True,
                "lang": self.lang,
            },
            {},
        ]
        if self.enable_hpi:
            attempts = [{**a, "enable_hpi": True} for a in attempts] + attempts

        last_err: Exception | None = None
        for kwargs in attempts:
            try:
                self._engine = PaddleOCR(**kwargs)
                return
            except (TypeError, ValueError) as e:
                last_err = e
                continue
        raise RuntimeError(f"Failed to initialize PaddleOCR: {last_err}")

    def predict(self, image: bytes | Path | Image.Image) -> list[OcrLine]:
        self._ensure_engine()
        if self._engine is None:
            return []

        img_input: Any
        if isinstance(image, Path):
            img_input = str(image)
        elif isinstance(image, Image.Image):
            img_input = np.array(image.convert("RGB"))
        elif isinstance(image, bytes):
            img = Image.open(io.BytesIO(image)).convert("RGB")
            img_input = np.array(img)
        else:
            img_input = image

        # Always init: if engine has no .predict, the old code raised
        # UnboundLocalError on `if result is None` (seen on quality profile pages).
        result = None
        if hasattr(self._engine, "predict"):
            try:
                result = self._engine.predict(img_input)
            except Exception as e:
                logger.debug("PaddleOCR.predict failed, falling back to ocr(): %s", e)
                result = None
        if result is None and hasattr(self._engine, "ocr"):
            try:
                result = self._engine.ocr(img_input, cls=True)
            except TypeError:
                try:
                    result = self._engine.ocr(img_input)
                except Exception as e:
                    logger.debug("PaddleOCR.ocr failed: %s", e)
                    result = None
            except Exception as e:
                logger.debug("PaddleOCR.ocr failed: %s", e)
                result = None

        return _parse_ocr_result(result)

    def unload(self) -> None:
        self._engine = None
        gc.collect()

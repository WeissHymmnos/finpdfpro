"""Mistral cloud OCR (api.mistral.ai). No local models.

Set ``MISTRAL_API_KEY``. Optional ``MISTRAL_OCR_MODEL`` (default
``mistral-ocr-latest``) and ``MISTRAL_API_BASE``.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import os
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PIL import Image

from finreportparser.ocr.base import OcrEngine, OcrLine

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "mistral-ocr-latest"
DEFAULT_BASE = "https://api.mistral.ai"


def mistral_api_key() -> str:
    return (os.getenv("MISTRAL_API_KEY") or os.getenv("MISTRAL_OCR_API_KEY") or "").strip()


def mistral_api_base() -> str:
    raw = (os.getenv("MISTRAL_API_BASE") or DEFAULT_BASE).strip().rstrip("/")
    return raw


def mistral_ocr_model() -> str:
    return (os.getenv("MISTRAL_OCR_MODEL") or DEFAULT_MODEL).strip() or DEFAULT_MODEL


def require_mistral_api_key() -> str:
    key = mistral_api_key()
    if not key:
        raise RuntimeError(
            "Mistral OCR needs MISTRAL_API_KEY (cloud only; nothing is stored in the repo)."
        )
    return key


def _image_to_png_bytes(image: bytes | Path | Image.Image) -> bytes:
    if isinstance(image, Path):
        data = image.read_bytes()
    elif isinstance(image, Image.Image):
        buf = io.BytesIO()
        image.convert("RGB").save(buf, format="PNG")
        return buf.getvalue()
    else:
        data = image
    try:
        img = Image.open(io.BytesIO(data)).convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return data


def _post_ocr(payload: dict[str, Any], *, timeout: float = 180.0) -> dict[str, Any]:
    key = require_mistral_api_key()
    url = mistral_api_base() + "/v1/ocr"
    body = json.dumps(payload).encode("utf-8")
    req = Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:800]
        raise RuntimeError(f"Mistral OCR HTTP {exc.code}: {detail}") from exc
    except URLError as exc:
        raise RuntimeError(f"Mistral OCR request failed: {exc.reason}") from exc
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Mistral OCR returned non-JSON") from exc
    if not isinstance(parsed, dict):
        raise RuntimeError("Mistral OCR payload is not an object")
    return parsed


def ocr_pdf_bytes(pdf_bytes: bytes, *, model: str | None = None) -> dict[str, Any]:
    encoded = base64.standard_b64encode(pdf_bytes).decode("ascii")
    return _post_ocr(
        {
            "model": model or mistral_ocr_model(),
            "document": {
                "type": "document_url",
                "document_url": f"data:application/pdf;base64,{encoded}",
            },
            "include_image_base64": False,
        }
    )


def ocr_image_bytes(image: bytes | Path | Image.Image, *, model: str | None = None) -> dict[str, Any]:
    png = _image_to_png_bytes(image)
    encoded = base64.standard_b64encode(png).decode("ascii")
    return _post_ocr(
        {
            "model": model or mistral_ocr_model(),
            "document": {
                "type": "image_url",
                "image_url": f"data:image/png;base64,{encoded}",
            },
            "include_image_base64": False,
        }
    )


def _page_markdown(page: dict[str, Any]) -> str:
    for key in ("markdown", "text", "content"):
        value = page.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def markdown_to_ocr_lines(markdown: str) -> list[OcrLine]:
    lines: list[OcrLine] = []
    for raw in markdown.splitlines():
        text = raw.strip()
        if not text:
            continue
        lines.append(OcrLine(text=text, confidence=1.0, bbox=None))
    if not lines and markdown.strip():
        lines.append(OcrLine(text=markdown.strip(), confidence=1.0, bbox=None))
    return lines


class MistralOcrEngine(OcrEngine):
    """Page-image OCR via Mistral cloud."""

    def __init__(self, *, model: str | None = None) -> None:
        self.model = model or mistral_ocr_model()

    def predict(self, image: bytes | Path | Image.Image) -> list[OcrLine]:
        payload = ocr_image_bytes(image, model=self.model)
        pages = payload.get("pages") or []
        if isinstance(pages, list) and pages and isinstance(pages[0], dict):
            return markdown_to_ocr_lines(_page_markdown(pages[0]))
        if isinstance(payload.get("markdown"), str):
            return markdown_to_ocr_lines(payload["markdown"])
        return []

    def unload(self) -> None:
        return None


def document_from_mistral_payload(
    payload: dict[str, Any],
    *,
    source: str,
    mode: str = "balanced",
) -> Any:
    """Map a Mistral OCR response onto DocumentResult."""
    from datetime import UTC, datetime

    from finreportparser.types import (
        BlockType,
        DocumentMetadata,
        DocumentResult,
        PageBlock,
        PageClass,
        PageResult,
        QualityMode,
    )

    raw_pages = payload.get("pages") or []
    pages: list[PageResult] = []
    if isinstance(raw_pages, list):
        for index, raw in enumerate(raw_pages):
            if not isinstance(raw, dict):
                continue
            md = _page_markdown(raw)
            page_index = raw.get("index")
            try:
                page_num = int(page_index) + 1 if page_index is not None else index + 1
            except (TypeError, ValueError):
                page_num = index + 1
            dims = raw.get("dimensions") if isinstance(raw.get("dimensions"), dict) else {}
            blocks = [
                PageBlock(type=BlockType.TEXT, text=md, confidence=1.0)
            ] if md.strip() else []
            pages.append(
                PageResult(
                    page_num=page_num,
                    blocks=blocks,
                    classification=PageClass.SCANNED if md else PageClass.BLANK,
                    needs_ocr=False,
                    width=dims.get("width"),
                    height=dims.get("height"),
                )
            )
    mode_map = {
        "fast": QualityMode.FAST,
        "balanced": QualityMode.BALANCED,
        "max-quality": QualityMode.MAX_QUALITY,
    }
    return DocumentResult(
        metadata=DocumentMetadata(
            title=Path(source).stem,
            source=source,
            mode=mode_map.get(mode, QualityMode.BALANCED),
            created_at=datetime.now(UTC).isoformat(),
        ),
        pages=pages,
        pipeline={
            "document_backend": "mistral",
            "ocr_model": payload.get("model") or mistral_ocr_model(),
            "pages_processed": (payload.get("usage_info") or {}).get("pages_processed"),
        },
    )


def parse_pdf_with_mistral(pdf_path: Path | str, *, mode: str = "balanced") -> Any:
    path = Path(pdf_path)
    payload = ocr_pdf_bytes(path.read_bytes())
    return document_from_mistral_payload(payload, source=str(path), mode=mode)

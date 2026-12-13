"""Small on-device table-structure backend (RapidTable / SLANet ONNX).

Used as an optional structure fallback when the text layer sees a table but
cannot recover its grid (formula-heavy tables). The model is a few MB and
runs through the same ONNX runtime as RapidOCR.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PIL import Image

from finreportparser.ocr.base import BaseTableExtractor

logger = logging.getLogger(__name__)


class RapidTableExtractor(BaseTableExtractor):
    estimated_ram_gb: float = 0.35

    def __init__(self) -> None:
        self._engine = None

    def _ensure_engine(self):
        if self._engine is None:
            from rapid_table import RapidTable

            self._engine = RapidTable()
        return self._engine

    def extract_table(self, image: bytes | Path | Image.Image) -> str:
        try:
            from finreportparser.ocr.structure import _TableParser

            engine = self._ensure_engine()
            payload: object = image
            if isinstance(image, Image.Image):
                import numpy as np

                payload = np.asarray(image.convert("RGB"))
            result = engine(payload)
            html = result.pred_htmls[0] if getattr(result, "pred_htmls", None) else ""
            if not html:
                return ""
            parser = _TableParser()
            parser.feed(html)
            if not parser.grid:
                return ""
            width = max(parser.max_col, 1)
            rows = []
            for r in range(max(row for row, _ in parser.grid) + 1):
                rows.append([parser.grid.get((r, c), "") for c in range(width)])
            if len(rows) < 2:
                return ""
            out = ["| " + " | ".join(rows[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
            out.extend("| " + " | ".join(r) + " |" for r in rows[1:])
            return "\n".join(out)
        except ImportError as e:
            if getattr(e, "name", "") == "rapid_table":
                raise ImportError("RapidTable is not installed. Install with: uv sync --extra rapidtable") from e
            raise
        except Exception as e:  # bad crop or model failure: keep caller's table
            logger.warning("RapidTable extraction failed: %s", e)
            return ""

    def unload(self) -> None:
        self._engine = None

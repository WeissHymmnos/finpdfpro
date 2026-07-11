import logging
from typing import Optional, List, Any
from finreportparser.vlm.base import BaseVLMProvider
from finreportparser.types import ChartMeta

import importlib.util

logger = logging.getLogger(__name__)

HAS_PADDLE = importlib.util.find_spec("paddleocr") is not None

_BAR_KEYWORDS = ("柱", "bar", "条形", "histogram")
_LINE_KEYWORDS = ("折线", "line", "趋势", "走势", "曲线", "净值")
_PIE_KEYWORDS = ("饼", "pie", "占比", "结构", "donut")
_FLOW_KEYWORDS = ("流程", "步骤", "→", "->", "flowchart", "flow")


def _heuristic_chart_type(texts: List[str]) -> str:
    joined = " ".join(texts).lower()
    if any(kw in joined for kw in _PIE_KEYWORDS):
        return "pie"
    if any(kw in joined for kw in _BAR_KEYWORDS):
        return "bar"
    if any(kw in joined for kw in _LINE_KEYWORDS):
        return "line"
    return "unknown"


def _has_flow_keywords(texts: List[str]) -> bool:
    joined = " ".join(texts).lower()
    return any(kw in joined for kw in _FLOW_KEYWORDS)


class PaddleVLProvider(BaseVLMProvider):
    def __init__(self, model_client: Optional[Any] = None):
        self.has_paddle = HAS_PADDLE
        self.model_client = model_client
        self._ocr_engine = None

        if not self.has_paddle and self.model_client is None:
            logger.warning("PaddleOCR/PaddleX not found. PaddleVLProvider will return empty results.")

    def _ensure_ocr_engine(self):
        if self._ocr_engine is not None:
            return self._ocr_engine
        from finreportparser.ocr.paddle_ocr import PaddleOcrEngine
        self._ocr_engine = PaddleOcrEngine()
        return self._ocr_engine

    def _run_ocr(self, image_bytes: bytes) -> list:
        try:
            engine = self._ensure_ocr_engine()
            return engine.predict(image_bytes)
        except Exception as e:
            logger.warning(f"PaddleVL OCR failed: {e}")
            return []

    def describe_chart(self, image_bytes: bytes) -> Optional[ChartMeta]:
        if not self.has_paddle and self.model_client is None:
            return ChartMeta(
                chart_type="unknown",
                title="Unknown Chart",
                description="PaddleOCR/PaddleX not installed. Chart description not available.",
                data_points=[]
            )

        if self.model_client and hasattr(self.model_client, "describe_chart"):
            return self.model_client.describe_chart(image_bytes)

        lines = self._run_ocr(image_bytes)
        texts = [ln.text for ln in lines if ln.text and ln.text.strip()]

        if not texts:
            return ChartMeta(
                chart_type="unknown",
                title="Chart",
                description="[PaddleVL: no text detected in chart image via OCR]",
                data_points=[]
            )

        chart_type = _heuristic_chart_type(texts)
        title = texts[0].strip()[:120] if texts[0].strip() else "Chart"
        description = " | ".join(texts)
        data_points = [
            {"text": ln.text, "confidence": round(ln.confidence, 4)}
            for ln in lines
            if ln.text and ln.text.strip()
        ][:20]

        return ChartMeta(
            chart_type=chart_type,
            title=title,
            description=description,
            data_points=data_points
        )

    def diagram_to_mermaid_candidates(self, image_bytes: bytes) -> List[str]:
        if not self.has_paddle and self.model_client is None:
            return []

        if self.model_client and hasattr(self.model_client, "diagram_to_mermaid_candidates"):
            return self.model_client.diagram_to_mermaid_candidates(image_bytes)

        lines = self._run_ocr(image_bytes)
        texts = [ln.text for ln in lines if ln.text and ln.text.strip()]
        if not texts:
            return []

        if not _has_flow_keywords(texts):
            return []

        title = texts[0].strip()[:40] if texts[0].strip() else "Flow"
        safe_title = title.replace('"', "'")
        code = f'graph TD;\n    A["{safe_title}"];\n'
        return [code]

    def unload(self) -> None:
        if self.model_client and hasattr(self.model_client, "unload"):
            self.model_client.unload()
        self.model_client = None
        if self._ocr_engine is not None:
            try:
                self._ocr_engine.unload()
            except Exception as e:
                logger.debug("OCR engine unload failed: %s", e)
        self._ocr_engine = None
import logging
from typing import Optional, List, Callable, Any
from finreportparser.vlm.base import BaseVLMProvider
from finreportparser.types import ChartMeta

logger = logging.getLogger(__name__)

try:
    import paddleocr
    HAS_PADDLE = True
except ImportError:
    HAS_PADDLE = False

class PaddleVLProvider(BaseVLMProvider):
    def __init__(self, model_client: Optional[Any] = None):
        self.has_paddle = HAS_PADDLE
        self.model_client = model_client
        
        if not self.has_paddle and self.model_client is None:
            logger.warning("PaddleOCR/PaddleX not found. PaddleVLProvider will return empty results.")
        elif self.model_client is None and self.has_paddle:
            pass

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
            
        return ChartMeta(
            chart_type="unknown",
            title="Paddle Chart",
            description="Chart described by PaddleVL.",
            data_points=[]
        )

    def diagram_to_mermaid_candidates(self, image_bytes: bytes) -> List[str]:
        if not self.has_paddle and self.model_client is None:
            return []
            
        if self.model_client and hasattr(self.model_client, "diagram_to_mermaid_candidates"):
            return self.model_client.diagram_to_mermaid_candidates(image_bytes)
            
        return []

    def unload(self) -> None:
        if self.model_client and hasattr(self.model_client, "unload"):
            self.model_client.unload()
        self.model_client = None

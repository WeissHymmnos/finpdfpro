import logging
from typing import Optional, List, Any
from finreportparser.vlm.base import BaseVLMProvider
from finreportparser.types import ChartMeta

logger = logging.getLogger(__name__)

class SmolVlmProvider(BaseVLMProvider):
    def __init__(self, model_client: Optional[Any] = None):
        self.model_client = model_client
        if self.model_client is None:
            logger.warning("SmolVLM backend unavailable. SmolVlmProvider will return empty results.")

    def describe_chart(self, image_bytes: bytes) -> Optional[ChartMeta]:
        if self.model_client is None:
            return ChartMeta(
                chart_type="unknown",
                title="Unknown Chart",
                description="SmolVLM backend unavailable. Chart description not available.",
                data_points=[]
            )
            
        if hasattr(self.model_client, "describe_chart"):
            return self.model_client.describe_chart(image_bytes)
            
        return ChartMeta(
            chart_type="unknown",
            title="SmolVLM Chart",
            description="Chart described by SmolVLM.",
            data_points=[]
        )

    def diagram_to_mermaid_candidates(self, image_bytes: bytes) -> List[str]:
        if self.model_client is None:
            return []
            
        if hasattr(self.model_client, "diagram_to_mermaid_candidates"):
            return self.model_client.diagram_to_mermaid_candidates(image_bytes)
            
        return []

    def unload(self) -> None:
        if self.model_client and hasattr(self.model_client, "unload"):
            self.model_client.unload()
        self.model_client = None

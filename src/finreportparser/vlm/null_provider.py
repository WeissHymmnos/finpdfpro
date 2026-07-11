from typing import Optional, List
from finreportparser.vlm.base import BaseVLMProvider
from finreportparser.types import ChartMeta

class NullVLM(BaseVLMProvider):
    def describe_chart(self, image_bytes: bytes) -> Optional[ChartMeta]:
        return ChartMeta(
            chart_type="unknown",
            title="Unknown Chart",
            description="VLM is disabled. Chart description not available.",
            data_points=[]
        )
        
    def diagram_to_mermaid_candidates(self, image_bytes: bytes) -> List[str]:
        return []
        
    def unload(self) -> None:
        pass

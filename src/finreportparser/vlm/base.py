from typing import Protocol, Optional, List
from finreportparser.types import ChartMeta

class BaseVLMProvider(Protocol):
    def describe_chart(self, image_bytes: bytes) -> Optional[ChartMeta]:
        ...
        
    def diagram_to_mermaid_candidates(self, image_bytes: bytes) -> List[str]:
        ...
        
    def unload(self) -> None:
        ...

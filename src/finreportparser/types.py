from enum import Enum
from typing import List, Dict, Any, Optional, Tuple
from pydantic import BaseModel, Field

class BlockType(str, Enum):
    TEXT = "text"
    TABLE = "table"
    IMAGE = "image"
    CHART = "chart"
    MERMAID = "mermaid"
    HEADER = "header"
    FOOTER = "footer"
    HEADING = "heading"

class QualityMode(str, Enum):
    FAST = "fast"
    BALANCED = "balanced"
    MAX_QUALITY = "max-quality"

class TableBackend(str, Enum):
    PADDLE = "paddle"
    MINERU = "mineru"

class VlmBackend(str, Enum):
    NONE = "none"
    PADDLE_VL = "paddle_vl"
    SMOLVLM = "smolvlm"
    LLAMACPP_HTTP = "llamacpp_http"

class PageClass(str, Enum):
    BLANK = "blank"
    TEXT_RICH = "text_rich"
    SCANNED = "scanned"
    TABLE_CANDIDATE = "table_candidate"
    CHART_CANDIDATE = "chart_candidate"
    MIXED = "mixed"

class BBox(BaseModel):
    x0: float
    y0: float
    x1: float
    y1: float

    def to_tuple(self) -> Tuple[float, float, float, float]:
        return (self.x0, self.y0, self.x1, self.y1)

class PageBlock(BaseModel):
    type: BlockType
    bbox: Optional[BBox] = None
    text: Optional[str] = None
    confidence: Optional[float] = None
    metadata: Optional[Dict[str, Any]] = None

class TableBlock(BaseModel):
    bbox: Optional[BBox] = None
    markdown: str
    confidence: Optional[float] = None
    backend: Optional[TableBackend] = None
    rows: Optional[int] = None
    cols: Optional[int] = None

class ImageRegion(BaseModel):
    bbox: BBox
    image_path: Optional[str] = None
    image_bytes: Optional[bytes] = None
    caption: Optional[str] = None

class ChartMeta(BaseModel):
    bbox: Optional[BBox] = None
    chart_type: Optional[str] = None
    description: str
    title: Optional[str] = None
    data_points: Optional[List[Dict[str, Any]]] = None

class MermaidBlock(BaseModel):
    bbox: Optional[BBox] = None
    code: str
    fallback_text: Optional[str] = None

class MetricItem(BaseModel):
    name: str
    raw_name: str
    value: Optional[float] = None
    unit: Optional[str] = None
    raw_value: str
    yoy: Optional[float] = None
    qoq: Optional[float] = None
    page_num: Optional[int] = None

Metrics = MetricItem

class NumberSpan(BaseModel):
    value: float
    unit: Optional[str] = None
    raw_text: str
    start_idx: int
    end_idx: int

class PageResult(BaseModel):
    page_num: int
    blocks: List[PageBlock] = Field(default_factory=list)
    classification: Optional[PageClass] = None
    needs_ocr: bool = False
    width: Optional[float] = None
    height: Optional[float] = None

class DocumentMetadata(BaseModel):
    title: Optional[str] = None
    source: str
    mode: QualityMode
    created_at: Optional[str] = None

class TocEntry(BaseModel):
    level: int
    title: str
    page: int

class DocumentResult(BaseModel):
    metadata: DocumentMetadata
    pages: List[PageResult] = Field(default_factory=list)
    metrics: List[MetricItem] = Field(default_factory=list)
    charts: List[ChartMeta] = Field(default_factory=list)
    mermaid: List[MermaidBlock] = Field(default_factory=list)
    toc: List[TocEntry] = Field(default_factory=list)
    quality: Optional[Dict[str, Any]] = None

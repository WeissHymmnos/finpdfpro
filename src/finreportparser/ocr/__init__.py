from finreportparser.ocr.base import BaseTableExtractor, OcrEngine, OcrLine
from finreportparser.ocr.paddle_ocr import PaddleOcrEngine
from finreportparser.ocr.structure import PaddleStructureExtractor

__all__ = [
    "OcrEngine",
    "OcrLine",
    "PaddleOcrEngine",
    "BaseTableExtractor",
    "PaddleStructureExtractor",
    "MistralOcrEngine",
]


def __getattr__(name: str):
    if name == "MistralOcrEngine":
        from finreportparser.ocr.mistral_ocr import MistralOcrEngine

        return MistralOcrEngine
    raise AttributeError(name)

from typing import Protocol, Union
from pathlib import Path
from dataclasses import dataclass
from PIL import Image

@dataclass
class OcrLine:
    text: str
    confidence: float
    bbox: list[list[float]] | None = None

class OcrEngine(Protocol):
    def predict(self, image: Union[bytes, Path, Image.Image]) -> list[OcrLine]:
        ...

    def unload(self) -> None:
        ...

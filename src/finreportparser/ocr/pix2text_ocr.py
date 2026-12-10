import io
from pathlib import Path

from PIL import Image

from finreportparser.ocr.base import BaseTableExtractor, OcrEngine, OcrLine
from finreportparser.ocr.formula_backend import Pix2TextRecognizer


class Pix2TextOcrEngine(OcrEngine):
    def __init__(self):
        self._recognizer = Pix2TextRecognizer()

    def predict(self, image: bytes | Path | Image.Image) -> list[OcrLine]:
        if isinstance(image, Path):
            image = image.read_bytes()
        elif isinstance(image, Image.Image):
            buf = io.BytesIO()
            image.convert("RGB").save(buf, format="JPEG")
            image = buf.getvalue()

        try:
            from finreportparser.ocr.pix2text_worker import Pix2TextClient

            client = Pix2TextClient.get_instance()
            res = client.call("recognize_page_elements", image)
            if not res:
                return []

            lines = []
            for e in res:
                text = e.get("text", "")
                if not text:
                    continue
                bbox = e.get("bbox")
                etype = e.get("type", "text")
                # Pix2Text usually gives a quad [[x0, y0], [x1, y1], [x2, y2], [x3, y3]] or [x0, y0, x1, y1]
                from finreportparser.ocr.paddle_ocr import _to_quad

                quad = _to_quad(bbox)
                lines.append(OcrLine(text=text, confidence=1.0, bbox=quad, type=etype))
            return lines
        except Exception:
            return []

    def unload(self) -> None:
        pass


class Pix2TextTableExtractor(BaseTableExtractor):
    estimated_ram_gb: float = 2.0

    def __init__(self):
        self._recognizer = Pix2TextRecognizer()

    def extract_table(self, image: bytes | Path | Image.Image) -> str:
        if isinstance(image, Path):
            image = image.read_bytes()
        elif isinstance(image, Image.Image):
            buf = io.BytesIO()
            image.convert("RGB").save(buf, format="JPEG")
            image = buf.getvalue()

        try:
            from finreportparser.ocr.pix2text_worker import Pix2TextClient

            client = Pix2TextClient.get_instance()
            res = client.call("recognize_page_markdown", image)
            return res or ""
        except Exception:
            return ""

    def unload(self) -> None:
        pass

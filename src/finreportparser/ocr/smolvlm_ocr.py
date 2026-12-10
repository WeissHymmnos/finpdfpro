from pathlib import Path

from PIL import Image

from finreportparser.ocr.base import OcrLine
from finreportparser.vlm.smolvlm import SmolVlmProvider


class SmolVlmOcrEngine:
    def __init__(self):
        self._provider = SmolVlmProvider()

    def predict(self, image: bytes | Path | Image.Image) -> list[OcrLine]:
        img_bytes = self._ensure_bytes(image)
        prompt = (
            "Transcribe the text in this image exactly as written. Preserve line breaks and paragraph structure. "
            "Do not hallucinate or repeat text. Output only the transcribed text without any conversational "
            "preamble or explanation."
        )
        res = self._provider._generate(img_bytes, prompt, max_new_tokens=1536)
        if not res:
            return []
        # Return as a single block since VLM doesn't give bounding boxes
        return [OcrLine(text=res, confidence=1.0, bbox=None)]

    def unload(self) -> None:
        self._provider.unload()

    def _ensure_bytes(self, image: bytes | Path | Image.Image) -> bytes:
        if isinstance(image, bytes):
            return image
        if isinstance(image, Path):
            return image.read_bytes()
        import io

        buf = io.BytesIO()
        image.convert("RGB").save(buf, format="JPEG")
        return buf.getvalue()


class SmolVlmTableExtractor:
    estimated_ram_gb = 0.5

    def __init__(self):
        self._provider = SmolVlmProvider()

    def extract_table(self, image: bytes | Path | Image.Image) -> str:
        img_bytes = self._ensure_bytes(image)
        prompt = "Convert this table into Markdown format."
        res = self._provider._generate(img_bytes, prompt, max_new_tokens=1024)
        return res or ""

    def unload(self) -> None:
        self._provider.unload()

    def _ensure_bytes(self, image: bytes | Path | Image.Image) -> bytes:
        if isinstance(image, bytes):
            return image
        if isinstance(image, Path):
            return image.read_bytes()
        import io

        buf = io.BytesIO()
        image.convert("RGB").save(buf, format="JPEG")
        return buf.getvalue()

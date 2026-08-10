from typing import Protocol

from finreportparser.types import FormulaMeta


class FormulaRecognizer(Protocol):
    def recognize(self, image_bytes: bytes) -> FormulaMeta | None: ...


class L0RegexRecognizer:
    def recognize(self, image_bytes: bytes) -> FormulaMeta | None:
        # L0 does not process images, relies solely on text regex
        return None

class NullFormulaRecognizer:
    def recognize(self, image_bytes: bytes) -> FormulaMeta | None:
        return None


class Pix2TextRecognizer:
    def __init__(self):
        self._engine = None
        self._disabled = False
        self._disabled_reason: str | None = None

    def _ensure_engine(self):
        if self._engine is not None:
            return
        try:
            from pix2text import Pix2Text

            try:
                self._engine = Pix2Text(device="cpu")
            except Exception:
                self._engine = Pix2Text.from_config()
        except Exception:
            self._engine = None

    def recognize(self, image_bytes: bytes) -> FormulaMeta | None:
        if self._disabled:
            return None
        try:
            from finreportparser.ocr.pix2text_worker import Pix2TextClient
            client = Pix2TextClient.get_instance()
            res = client.call("recognize_formula", image_bytes)
            if res:
                return FormulaMeta(latex=res, source="pix2text", confidence=1.0)
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            # Permanent worker init failures: disable for process lifetime
            msg = str(e)
            if "failed to initialize" in msg or "unavailable (cached)" in msg:
                self._disabled = True
                self._disabled_reason = msg
                logger.warning(
                    "Pix2Text formula recognition disabled for this process: %s", e
                )
            else:
                logger.warning("Pix2Text formula recognition failed: %s", e)
        return None

    def recognize_mixed(self, image_bytes: bytes) -> str | None:
        # We can implement this similarly, but for now just fallback
        return None

    def recognize_page_markdown(self, image_path: str, out_dir: str = "/tmp/p2t_out") -> str | None:
        try:
            from finreportparser.ocr.pix2text_worker import Pix2TextClient
            client = Pix2TextClient.get_instance()

            with open(image_path, "rb") as f:
                img_bytes = f.read()

            res = client.call("recognize_page_markdown", img_bytes)
            return res
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.warning("Pix2Text page recognition failed: %s", e)
            return None


def get_formula_backend(name: str) -> FormulaRecognizer:
    if name == "l0":
        return L0RegexRecognizer()
    elif name in ("l1", "pix2text"):
        return Pix2TextRecognizer()
    elif name == "smolvlm":
        return SmolVlmFormulaRecognizer()
    return NullFormulaRecognizer()

class SmolVlmFormulaRecognizer:
    def __init__(self):
        from finreportparser.vlm.smolvlm import SmolVlmProvider
        self._provider = SmolVlmProvider()

    def recognize(self, image_bytes: bytes) -> FormulaMeta | None:
        prompt = "Extract the mathematical formula from this image. Output only the pure LaTeX code without markdown blocks or any other text."
        res = self._provider._generate(image_bytes, prompt, max_new_tokens=256)
        if res:
            # Clean up potential markdown blocks the VLM might still output
            res = res.replace("```latex", "").replace("```math", "").replace("```", "").strip()
            # Clean latex formatting just like we do for Pix2Text
            return FormulaMeta(latex=res, source="smolvlm", confidence=1.0)
        return None

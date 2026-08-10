"""Formula recognition backends (L0 text, Pix2Text L1, SmolVLM)."""

from __future__ import annotations

import io
import logging
from typing import Protocol

from finreportparser.types import FormulaMeta

logger = logging.getLogger(__name__)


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
    """L1 formula OCR via Pix2Text on a CPU-safe path.

    Default is **in-process** ``create_pix2text_engine`` (reliable when ORT has
    only CPUExecutionProvider). Optional worker process is opt-in via
    ``FINREPORTPARSER_PIX2TEXT_WORKER=1`` — starting a worker after the parent
    already loaded CUDA/Paddle can deadlock for minutes.
    """

    def __init__(self):
        self._engine = None
        self._worker_disabled = False
        self._inline_disabled = False
        self._disabled_reason: str | None = None

    def _use_worker(self) -> bool:
        import os

        return os.environ.get("FINREPORTPARSER_PIX2TEXT_WORKER", "").strip().lower() in (
            "1",
            "true",
            "yes",
            "on",
        )

    def _ensure_inline_engine(self):
        if self._engine is not None:
            return self._engine
        from finreportparser.ocr.pix2text_engine import create_pix2text_engine

        self._engine = create_pix2text_engine(enable_table=False, enable_formula=True)
        return self._engine

    def _recognize_inline(self, image_bytes: bytes) -> FormulaMeta | None:
        if self._inline_disabled:
            return None
        try:
            from PIL import Image

            engine = self._ensure_inline_engine()
        except Exception as e:
            # Permanent: engine cannot be constructed on this machine
            self._inline_disabled = True
            self._disabled_reason = str(e)
            logger.warning("Pix2Text inline engine disabled: %s", e)
            return None
        try:
            img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
            res = engine.recognize_formula(img)
            if res:
                latex = str(res).strip()
                if latex:
                    return FormulaMeta(latex=latex, source="pix2text", confidence=1.0)
        except Exception as e:
            # Per-image failures stay transient (bad crop / empty region)
            logger.warning("Pix2Text inline formula recognition failed: %s", e)
        return None

    def _recognize_worker(self, image_bytes: bytes) -> FormulaMeta | None:
        if self._worker_disabled or not self._use_worker():
            return None
        try:
            from finreportparser.ocr.pix2text_worker import Pix2TextClient

            client = Pix2TextClient.get_instance()
            res = client.call("recognize_formula", image_bytes)
            if res:
                return FormulaMeta(latex=res, source="pix2text", confidence=1.0)
        except Exception as e:
            msg = str(e)
            if "failed to initialize" in msg or "unavailable (cached)" in msg or "timeout" in msg.lower():
                self._worker_disabled = True
                self._disabled_reason = msg
                logger.warning(
                    "Pix2Text worker unavailable, using inline CPU only: %s", e
                )
            else:
                logger.warning("Pix2Text worker call failed: %s", e)
        return None

    def recognize(self, image_bytes: bytes) -> FormulaMeta | None:
        # 1) In-process CPU engine (default — no fork/CUDA deadlock)
        meta = self._recognize_inline(image_bytes)
        if meta is not None:
            return meta
        # 2) Optional worker (opt-in)
        return self._recognize_worker(image_bytes)

    def recognize_mixed(self, image_bytes: bytes) -> str | None:
        return None

    def recognize_page_markdown(
        self, image_path: str, out_dir: str = "/tmp/p2t_out"
    ) -> str | None:
        try:
            from finreportparser.ocr.pix2text_worker import Pix2TextClient

            client = Pix2TextClient.get_instance()
            with open(image_path, "rb") as f:
                img_bytes = f.read()
            return client.call("recognize_page_markdown", img_bytes)
        except Exception as e:
            logger.warning("Pix2Text page recognition failed: %s", e)
            return None


class SmolVlmFormulaRecognizer:
    def __init__(self):
        from finreportparser.vlm.smolvlm import SmolVlmProvider

        self._provider = SmolVlmProvider()

    def recognize(self, image_bytes: bytes) -> FormulaMeta | None:
        prompt = (
            "Extract the mathematical formula from this image. "
            "Output only the pure LaTeX code without markdown blocks or any other text."
        )
        res = self._provider._generate(image_bytes, prompt, max_new_tokens=256)
        if res:
            res = (
                res.replace("```latex", "")
                .replace("```math", "")
                .replace("```", "")
                .strip()
            )
            return FormulaMeta(latex=res, source="smolvlm", confidence=1.0)
        return None


def resolve_formula_backend_name(name: str | None) -> str:
    """Normalize formula backend aliases (``auto`` → ``pix2text``)."""
    if not name or name == "none":
        return "none"
    key = str(name).strip().lower()
    if key in ("auto", "l1", "pix2text", "p2t"):
        return "pix2text"
    if key in ("l0", "regex"):
        return "l0"
    if key in ("smolvlm", "vlm"):
        return "smolvlm"
    return key


def get_formula_backend(name: str) -> FormulaRecognizer:
    """Return a formula recognizer. ``auto`` / ``l1`` map to Pix2Text (CPU-safe)."""
    key = resolve_formula_backend_name(name)
    if key == "l0":
        return L0RegexRecognizer()
    if key == "pix2text":
        return Pix2TextRecognizer()
    if key == "smolvlm":
        return SmolVlmFormulaRecognizer()
    return NullFormulaRecognizer()

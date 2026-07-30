"""Shared Unlimited-OCR model manager (singleton).

**Experimental.** The baidu/Unlimited-OCR integration uses generic VLM
prompts and is not fully validated against the model's private API. Prefer
``paddle`` / ``edge`` backends for production.

Heavy transformers model is loaded once and reused across OCR/table/VLM adapters.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class UnlimitedOcrModelManager:
    """Lazy singleton around baidu/Unlimited-OCR."""

    _instance: UnlimitedOcrModelManager | None = None

    def __new__(cls) -> UnlimitedOcrModelManager:
        if cls._instance is None:
            inst = super().__new__(cls)
            inst.model = None
            inst.tokenizer = None
            inst.init_failed = False
            cls._instance = inst
        return cls._instance

    def __init__(self) -> None:
        # Attributes are initialized in __new__ for the singleton instance.
        if not hasattr(self, "model"):
            self.model: Any = None
            self.tokenizer: Any = None
            self.init_failed: bool = False

    def lazy_init(self) -> bool:
        if self.model is not None and self.tokenizer is not None:
            return True
        if self.init_failed:
            return False

        try:
            import torch
            from transformers import AutoModel, AutoTokenizer

            model_id = "baidu/Unlimited-OCR"

            logger.info("Loading Unlimited-OCR tokenizer...")
            self.tokenizer = AutoTokenizer.from_pretrained(model_id, trust_remote_code=True)

            logger.info("Loading Unlimited-OCR model...")
            dtype = torch.bfloat16 if torch.cuda.is_available() and torch.cuda.is_bf16_supported() else torch.float16
            self.model = AutoModel.from_pretrained(
                model_id, trust_remote_code=True, torch_dtype=dtype, device_map="auto"
            )
            self.model.eval()
            return True
        except ImportError:
            logger.warning("transformers or torch not installed. Unlimited-OCR backend unavailable.")
            self.init_failed = True
            return False
        except Exception as e:
            logger.warning("Failed to load Unlimited-OCR model: %s", e)
            self.init_failed = True
            return False

    def predict(self, image_bytes: bytes, task: str = "markdown") -> str:
        if not self.lazy_init():
            return ""

        try:
            import io

            from PIL import Image

            image = Image.open(io.BytesIO(image_bytes)).convert("RGB")

            # Generic VLM prompts; model-specific instructions may differ.
            if task == "table":
                prompt = "Please extract the table from this image and output as Markdown format."
            elif task == "chart":
                prompt = (
                    "Describe this chart in detail. What type of chart is it, "
                    "what is the title, and what are the key data points or trends?"
                )
            elif task == "mermaid":
                prompt = "Convert this diagram to a Mermaid.js graph. Output only the Mermaid code block."
            else:
                prompt = "Extract the text and layout from this document image in Markdown format."

            if hasattr(self.model, "chat"):
                return self.model.chat(self.tokenizer, image, ocr_type="ocr")

            messages = [
                {
                    "role": "user",
                    "content": [{"type": "image"}, {"type": "text", "text": prompt}],
                }
            ]

            try:
                text = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            except Exception:
                text = f"USER: <image>\n{prompt}\nASSISTANT: "

            try:
                inputs = self.tokenizer(text, images=[image], return_tensors="pt")
            except TypeError:
                inputs = self.tokenizer(text, return_tensors="pt")

            device = getattr(self.model, "device", None)
            if device is not None:
                inputs = {k: v.to(device) if hasattr(v, "to") else v for k, v in inputs.items()}

            outputs = self.model.generate(**inputs, max_new_tokens=2048, do_sample=False)

            input_len = inputs["input_ids"].shape[1]
            generated_ids = outputs[0][input_len:]
            return self.tokenizer.decode(generated_ids, skip_special_tokens=True)
        except Exception as e:
            logger.error("Unlimited-OCR inference failed: %s", e)
            return ""

    def unload(self) -> None:
        # Keep model resident: reloading ~6.6GB per page is prohibitive.
        return


global_unlimited_ocr_manager = UnlimitedOcrModelManager()

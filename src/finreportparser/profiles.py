"""Named quality profiles optimizing the speed / quality / load triangle.

Profiles are presets applied as config overrides. Users can still override
individual flags via CLI.
"""

from __future__ import annotations

from typing import Any

# Three primary profiles for the speed/quality/load product goals.
PROFILES: dict[str, dict[str, Any]] = {
    # Fastest + lightest: text layer only, no OCR/structure/VLM
    "lite": {
        "mode": "fast",
        "table_backend": "paddle",  # unused when allow_structure=false
        "vlm_backend": "none",
        "formula_backend": "l0",
        "prefer_text_tables": True,
        "allow_structure": False,
        "allow_ocr": False,
        "allow_vlm": False,
        "max_vlm_images": 0,
        "workers": 1,
        "cpu_threads": 2,
        "image_max_edge": 512,
    },
    # Default production: text tables first; structure only as fallback;
    # OCR only when garbled/scanned; VLM OCR-first for chart pages only.
    "balanced": {
        "mode": "balanced",
        "ocr_backend": "rapidocr",
        "table_backend": "paddle",
        "vlm_backend": "none",  # charts get OCR-describe via paddle_vl if installed
        # Balanced = small OCR, no heavy formula model; quality owns Pix2Text.
        "formula_backend": "l0",
        "prefer_text_tables": True,
        "allow_structure": True,
        "structure_only_if_text_weak": True,
        "allow_ocr": True,
        "allow_vlm": False,  # keep load low; use --vlm-backend edge to enable
        "max_vlm_images": 3,
        "workers": 1,
        "cpu_threads": 4,
        "image_max_edge": 640,
    },
    # Best quality: text tables + structure fallback + edge VLM charts
    "quality": {
        "mode": "max-quality",
        "table_backend": "paddle",
        "vlm_backend": "edge",
        "formula_backend": "auto",
        "prefer_text_tables": True,
        "allow_structure": True,
        "structure_only_if_text_weak": False,
        "allow_ocr": True,
        "allow_vlm": True,
        "max_vlm_images": 6,
        "workers": 1,
        "cpu_threads": 4,
        "image_max_edge": 768,
    },
    # Entire PDF sent to Mistral OCR in the cloud. Needs MISTRAL_API_KEY.
    "cloud": {
        "mode": "balanced",
        "document_backend": "mistral",
        "ocr_backend": "mistral",
        "table_backend": "paddle",
        "vlm_backend": "none",
        "formula_backend": "none",
        "prefer_text_tables": False,
        "allow_structure": False,
        "allow_ocr": True,
        "allow_vlm": False,
        "max_vlm_images": 0,
        "workers": 1,
        "cpu_threads": 2,
        "image_max_edge": 640,
    },
}

# Aliases for CLI convenience
PROFILE_ALIASES: dict[str, str] = {
    "fast": "lite",
    "default": "balanced",
    "max-quality": "quality",
    "max_quality": "quality",
    "hq": "quality",
    "mistral": "cloud",
    "mistral-ocr": "cloud",
}


def auto_detect_device() -> str:
    """Detect best available compute device."""
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda"
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            return "mps"
    except (ImportError, OSError, RuntimeError):
        pass
    try:
        import paddle

        if paddle.device.is_compiled_with_cuda() and paddle.device.cuda.device_count() > 0:
            return "paddle_gpu"
    except (ImportError, OSError, RuntimeError):
        pass
    return "cpu"


def auto_resolve_profile() -> str:
    """Choose profile based on detected hardware."""
    device = auto_detect_device()
    if device in ("cuda", "paddle_gpu"):
        return "balanced"
    if device == "mps":
        return "balanced"
    return "lite"


def resolve_profile(name: str | None) -> dict[str, Any]:
    if not name or name == "auto":
        return dict(PROFILES[auto_resolve_profile()])
    key = PROFILE_ALIASES.get(name, name)
    if key not in PROFILES:
        raise ValueError(
            f"Unknown profile {name!r}. Choose from: {', '.join(PROFILES)} (aliases: {', '.join(PROFILE_ALIASES)})"
        )
    return dict(PROFILES[key])

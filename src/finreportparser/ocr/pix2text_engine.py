"""Reliable Pix2Text engine construction for CPU-only ORT environments.

Pix2Text / RapidOCR may request CUDAExecutionProvider even when the installed
onnxruntime build only exposes CPU (and Azure) providers. Calling
``Pix2Text.from_config()`` without an explicit device then hard-fails.

This module always picks a device that ORT can actually run and constructs
Pix2Text with explicit ``device=`` (never bare ``from_config()``).
"""

from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)


def ort_available_providers() -> list[str]:
    try:
        import onnxruntime as ort

        return list(ort.get_available_providers())
    except Exception:
        return []


def resolve_pix2text_device(preferred: str | None = None) -> str:
    """Return ``cpu`` / ``cuda`` / ``mps`` that is safe for this ORT build."""
    providers = ort_available_providers()
    has_ort_cuda = "CUDAExecutionProvider" in providers

    # Explicit override (tests / CLI)
    env = (os.environ.get("FINREPORTPARSER_PIX2TEXT_DEVICE") or "").strip().lower()
    if env in ("cpu", "cuda", "gpu", "mps"):
        if env in ("cuda", "gpu") and not has_ort_cuda:
            logger.warning(
                "FINREPORTPARSER_PIX2TEXT_DEVICE=%s but ORT has no CUDA EP "
                "(providers=%s); forcing cpu",
                env,
                providers,
            )
            return "cpu"
        return "cpu" if env == "gpu" else env

    if preferred:
        pref = preferred.lower().strip()
        if pref in ("cuda", "gpu") and has_ort_cuda:
            try:
                import torch

                if torch.cuda.is_available():
                    return "cuda"
            except Exception:
                pass
        if pref == "mps":
            try:
                import torch

                if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                    return "mps"
            except Exception:
                pass
        if pref == "cpu":
            return "cpu"

    # Auto: only use CUDA when both torch and ORT agree
    try:
        import torch

        if has_ort_cuda and torch.cuda.is_available():
            return "cuda"
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            # MPS still often breaks ORT submodules; prefer cpu for formula OCR
            return "cpu"
    except Exception:
        pass
    return "cpu"


def create_pix2text_engine(
    *,
    device: str | None = None,
    enable_table: bool = False,
    enable_formula: bool = True,
) -> Any:
    """Construct a Pix2Text instance that works on CPU-only ORT.

    Raises RuntimeError if all construction attempts fail.
    """
    from pix2text import Pix2Text

    chosen = resolve_pix2text_device(device)
    providers = ort_available_providers()
    last_err: Exception | None = None

    # Prefer explicit device; never bare from_config() which auto-picks CUDA EP.
    attempts: list[tuple[str, dict[str, Any]]] = [
        (
            f"Pix2Text(device={chosen!r}, enable_table={enable_table})",
            {
                "device": chosen,
                "enable_table": enable_table,
                "enable_formula": enable_formula,
            },
        ),
    ]
    if chosen != "cpu":
        attempts.append(
            (
                "Pix2Text(device='cpu', enable_table=...)",
                {
                    "device": "cpu",
                    "enable_table": enable_table,
                    "enable_formula": enable_formula,
                },
            )
        )
    # Last resort: from_config with explicit device=cpu
    attempts.append(
        (
            "Pix2Text.from_config(device='cpu')",
            {"_from_config": True, "device": "cpu"},
        )
    )

    for label, kwargs in attempts:
        try:
            if kwargs.pop("_from_config", False):
                engine = Pix2Text.from_config(
                    enable_formula=enable_formula,
                    enable_table=enable_table,
                    device=kwargs.get("device", "cpu"),
                )
            else:
                engine = Pix2Text(**kwargs)
            logger.info(
                "Pix2Text ready via %s (ort_providers=%s)",
                label,
                providers,
            )
            return engine
        except Exception as e:
            last_err = e
            logger.debug("Pix2Text init attempt failed (%s): %s", label, e)
            continue

    raise RuntimeError(
        f"Pix2Text init failed (device={chosen}, ort_providers={providers}): {last_err}"
    )

"""Profile presets and load_config wiring."""

from types import SimpleNamespace
from unittest.mock import Mock, patch

from finreportparser.config import load_config
from finreportparser.profiles import PROFILES, auto_detect_device, resolve_profile


def test_resolve_profile_names() -> None:
    assert resolve_profile("lite")["allow_structure"] is False
    assert resolve_profile("lite")["allow_vlm"] is False
    assert resolve_profile("balanced")["prefer_text_tables"] is True
    assert resolve_profile("quality")["allow_vlm"] is True
    assert resolve_profile("fast")["mode"] == "fast"  # alias


def test_load_config_profile_lite() -> None:
    cfg = load_config(overrides={"profile": "lite"})
    assert cfg.mode == "fast"
    assert cfg.allow_structure is False
    assert cfg.allow_ocr is False
    assert cfg.allow_vlm is False
    assert cfg.prefer_text_tables is True
    assert cfg.vlm_backend == "none"


def test_load_config_profile_balanced_defaults() -> None:
    cfg = load_config(overrides={"profile": "balanced"})
    assert cfg.prefer_text_tables is True
    assert cfg.structure_only_if_text_weak is True
    assert cfg.allow_structure is True
    assert cfg.ocr_backend == "rapidocr"
    assert cfg.formula_backend == "l0"
    # Balanced keeps VLM off by default for low load
    assert cfg.allow_vlm is False or cfg.vlm_backend == "none"


def test_cli_override_beats_profile() -> None:
    cfg = load_config(overrides={"profile": "lite", "allow_structure": True, "mode": "balanced"})
    assert cfg.mode == "balanced"
    assert cfg.allow_structure is True


def test_all_profiles_defined() -> None:
    assert set(PROFILES) == {"lite", "balanced", "quality", "cloud"}


def test_broken_optional_torch_installation_falls_back_to_cpu() -> None:
    torch = SimpleNamespace(cuda=SimpleNamespace(is_available=Mock(side_effect=RuntimeError("driver unavailable"))))
    with patch.dict("sys.modules", {"torch": torch, "paddle": None}):
        assert auto_detect_device() == "cpu"


def test_cuda_build_without_gpu_does_not_enable_gpu_profile() -> None:
    paddle = SimpleNamespace(
        device=SimpleNamespace(is_compiled_with_cuda=lambda: True, cuda=SimpleNamespace(device_count=lambda: 0))
    )
    with patch.dict("sys.modules", {"torch": None, "paddle": paddle}):
        assert auto_detect_device() == "cpu"

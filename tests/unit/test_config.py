import pytest

from finreportparser.config import load_config
from finreportparser.exceptions import ConfigError


def test_load_config_default():
    config = load_config()
    assert config.mode == "balanced"
    assert config.workers == 1
    assert config.table_backend == "paddle"
    assert config.vlm_backend == "none"
    assert config.image_max_edge == 640
    assert config.prefer_text_tables is True
    assert config.strip_headers_footers is True


def test_strip_headers_footers_override():
    on = load_config(overrides={"strip_headers_footers": True})
    off = load_config(overrides={"strip_headers_footers": False})
    assert on.strip_headers_footers is True
    assert off.strip_headers_footers is False


def test_mineru_marker_style_options():
    cfg = load_config()
    assert cfg.parse_method == "auto"
    assert cfg.reading_order == "columns"
    assert cfg.emit_content_list is True
    ocr = load_config(overrides={"parse_method": "ocr", "reading_order": "simple"})
    assert ocr.parse_method == "ocr"
    assert ocr.reading_order == "simple"


def test_load_config_fast():
    config = load_config(overrides={"mode": "fast"})
    assert config.mode == "fast"
    assert config.image_max_edge == 512
    assert config.allow_structure is False


def test_load_config_max_quality():
    config = load_config(overrides={"mode": "max-quality"})
    assert config.mode == "max-quality"
    assert config.table_backend == "paddle"
    assert config.vlm_backend == "edge"
    assert config.allow_vlm is True


def test_load_config_invalid_mode():
    with pytest.raises(ConfigError):
        load_config(overrides={"mode": "turbo"})


def test_load_config_invalid_workers():
    with pytest.raises(ConfigError):
        load_config(overrides={"workers": 0})


def test_load_config_invalid_image_max_edge():
    with pytest.raises(ConfigError):
        load_config(overrides={"image_max_edge": 100})  # below minimum 512

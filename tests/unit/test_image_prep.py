"""Scan preprocess + OCR-scale resize (P0 old_scans)."""

from __future__ import annotations

import io

from PIL import Image

from finreportparser.utils.image_prep import prepare_scan_bytes, prepare_scan_pil, resize_pil


def _gray_png(*, size: tuple[int, int] = (200, 100), color: tuple[int, int, int] = (80, 80, 80)) -> bytes:
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_resize_pil_allows_scan_scale_above_768():
    img = Image.new("RGB", (2000, 1400), "white")
    out = resize_pil(img, max_edge=1280)
    assert max(out.size) == 1280
    assert max(out.size) > 768


def test_prepare_scan_pil_returns_rgb_same_size():
    img = Image.new("RGB", (120, 80), (40, 40, 40))
    out = prepare_scan_pil(img)
    assert out.mode == "RGB"
    assert out.size == (120, 80)


def test_prepare_scan_bytes_runs_on_png_and_respects_max_edge():
    raw = _gray_png(size=(1600, 900))
    out = prepare_scan_bytes(raw, max_edge=1280)
    img = Image.open(io.BytesIO(out))
    assert max(img.size) <= 1280
    assert img.size[0] > 0

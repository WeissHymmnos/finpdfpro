"""CPU-safe Pix2Text device resolution and formula backend wiring."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from finreportparser.ocr.formula_backend import (
    NullFormulaRecognizer,
    Pix2TextRecognizer,
    get_formula_backend,
    resolve_formula_backend_name,
)
from finreportparser.ocr.pix2text_engine import resolve_pix2text_device


def test_resolve_formula_backend_auto_is_pix2text():
    assert resolve_formula_backend_name("auto") == "pix2text"
    assert resolve_formula_backend_name("l1") == "pix2text"
    assert resolve_formula_backend_name("pix2text") == "pix2text"
    assert resolve_formula_backend_name("l0") == "l0"
    assert resolve_formula_backend_name("none") == "none"


def test_get_formula_backend_auto_returns_pix2text_recognizer():
    """Bug: auto previously fell through to NullFormulaRecognizer."""
    rec = get_formula_backend("auto")
    assert isinstance(rec, Pix2TextRecognizer)
    rec_l1 = get_formula_backend("l1")
    assert isinstance(rec_l1, Pix2TextRecognizer)
    assert isinstance(get_formula_backend("none"), NullFormulaRecognizer)


def test_resolve_device_forces_cpu_without_ort_cuda(monkeypatch):
    monkeypatch.delenv("FINREPORTPARSER_PIX2TEXT_DEVICE", raising=False)
    with patch(
        "finreportparser.ocr.pix2text_engine.ort_available_providers",
        return_value=["CPUExecutionProvider", "AzureExecutionProvider"],
    ):
        # Even if torch.cuda is true, no ORT CUDA → cpu
        with patch.dict("sys.modules", {}):
            dev = resolve_pix2text_device("cuda")
            assert dev == "cpu"
            assert resolve_pix2text_device(None) == "cpu"


def test_resolve_device_env_override_cpu(monkeypatch):
    monkeypatch.setenv("FINREPORTPARSER_PIX2TEXT_DEVICE", "cpu")
    assert resolve_pix2text_device("cuda") == "cpu"


def test_recognizer_uses_inline_by_default():
    rec = Pix2TextRecognizer()
    fake_meta_latex = r"w_i = 1/\sigma_i"
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (32, 16), color=(255, 255, 255)).save(buf, format="PNG")
    png = buf.getvalue()

    mock_engine = MagicMock()
    mock_engine.recognize_formula.return_value = fake_meta_latex
    with patch.object(rec, "_ensure_inline_engine", return_value=mock_engine):
        with patch.object(rec, "_recognize_worker") as worker:
            meta = rec.recognize(png)
            worker.assert_not_called()  # default path is inline-only when success
    assert meta is not None
    assert meta.latex == fake_meta_latex
    assert meta.source == "pix2text"


def test_recognizer_worker_opt_in(monkeypatch):
    monkeypatch.setenv("FINREPORTPARSER_PIX2TEXT_WORKER", "1")
    rec = Pix2TextRecognizer()
    assert rec._use_worker() is True
    from finreportparser.types import FormulaMeta

    with patch.object(rec, "_recognize_inline", return_value=None):
        with patch.object(
            rec,
            "_recognize_worker",
            return_value=FormulaMeta(latex=r"a=b", source="pix2text", confidence=1.0),
        ) as w:
            meta = rec.recognize(b"x")
            w.assert_called()
    assert meta is not None and meta.latex == r"a=b"


@pytest.mark.pix2text
def test_create_pix2text_engine_cpu_real():
    pytest.importorskip("pix2text")
    from finreportparser.ocr.pix2text_engine import create_pix2text_engine

    engine = create_pix2text_engine(device="cpu", enable_table=False)
    assert engine is not None
    assert hasattr(engine, "recognize_formula")

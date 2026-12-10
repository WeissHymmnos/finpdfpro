"""Pix2TextClient must cache init failure (no re-spawn per formula crop)."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from finreportparser.ocr.formula_backend import Pix2TextRecognizer
from finreportparser.ocr.pix2text_worker import Pix2TextClient


@pytest.fixture(autouse=True)
def _reset_client():
    Pix2TextClient.reset_for_tests()
    yield
    Pix2TextClient.reset_for_tests()


def test_get_instance_caches_init_failure():
    calls = {"n": 0}

    def boom():
        calls["n"] += 1
        raise RuntimeError("worker boom")

    with patch.object(Pix2TextClient, "__init__", side_effect=boom):
        with pytest.raises(RuntimeError, match="worker boom"):
            Pix2TextClient.get_instance()
        # Second call must not re-invoke __init__
        with pytest.raises(RuntimeError, match="unavailable \\(cached\\)"):
            Pix2TextClient.get_instance()
    assert calls["n"] == 1


def test_recognizer_inline_preferred_without_worker_env(monkeypatch):
    monkeypatch.delenv("FINREPORTPARSER_PIX2TEXT_WORKER", raising=False)
    rec = Pix2TextRecognizer()
    assert rec._use_worker() is False
    with patch.object(rec, "_recognize_inline", return_value=None) as inline:
        with patch.object(rec, "_recognize_worker", return_value=None) as worker:
            assert rec.recognize(b"fake") is None
            inline.assert_called()
            # worker path is still invoked after inline None, but no-ops when not opt-in
            worker.assert_called()

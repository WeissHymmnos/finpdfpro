"""Pix2TextClient must cache init failure (no re-spawn per formula crop)."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from finreportparser.ocr.pix2text_worker import Pix2TextClient
from finreportparser.ocr.formula_backend import Pix2TextRecognizer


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


def test_recognizer_disables_after_init_failure():
    rec = Pix2TextRecognizer()

    def boom_instance():
        raise RuntimeError("Pix2Text worker failed to initialize: no cuda")

    with patch(
        "finreportparser.ocr.pix2text_worker.Pix2TextClient.get_instance",
        side_effect=boom_instance,
    ):
        assert rec.recognize(b"fake") is None
        assert rec._disabled is True
        # subsequent calls short-circuit without calling get_instance again
        with patch(
            "finreportparser.ocr.pix2text_worker.Pix2TextClient.get_instance",
            side_effect=AssertionError("should not call"),
        ):
            assert rec.recognize(b"fake2") is None

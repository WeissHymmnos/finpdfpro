"""Batch runner tests with mocked parse."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from finreportparser.batch.runner import _process_single_pdf, run_batch
from finreportparser.config import load_config
from finreportparser.extract.pdf_text import CorruptPdfError, EncryptedPdfError


def test_process_single_pdf_success(tmp_path: Path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF")
    cfg = load_config(overrides={"profile": "lite"})
    with patch(
        "finreportparser.batch.runner.parse_pdf_to_files",
        return_value=(tmp_path / "a.md", tmp_path / "a.json"),
    ):
        path, ok, md, js, err = _process_single_pdf(pdf, cfg, str(tmp_path), resume=False)
    assert ok is True
    assert err is None
    assert path == pdf
    assert md is not None


def test_process_single_pdf_encrypted(tmp_path: Path):
    pdf = tmp_path / "enc.pdf"
    pdf.write_bytes(b"%PDF")
    cfg = load_config(overrides={"profile": "lite"})
    with patch(
        "finreportparser.batch.runner.parse_pdf_to_files",
        side_effect=EncryptedPdfError("locked"),
    ):
        _, ok, _, _, err = _process_single_pdf(pdf, cfg, None, resume=True)
    assert ok is False
    assert err is not None
    assert err.startswith("SKIP:")


def test_process_single_pdf_corrupt(tmp_path: Path):
    pdf = tmp_path / "bad.pdf"
    pdf.write_bytes(b"nope")
    cfg = load_config(overrides={"profile": "lite"})
    with patch(
        "finreportparser.batch.runner.parse_pdf_to_files",
        side_effect=CorruptPdfError("broken"),
    ):
        _, ok, _, _, err = _process_single_pdf(pdf, cfg, None, resume=True)
    assert ok is False
    assert err is not None
    assert "SKIP:" in err


def test_process_single_pdf_generic_fail(tmp_path: Path):
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"%PDF")
    cfg = load_config(overrides={"profile": "lite"})
    with patch(
        "finreportparser.batch.runner.parse_pdf_to_files",
        side_effect=RuntimeError("boom"),
    ):
        _, ok, _, _, err = _process_single_pdf(pdf, cfg, None, resume=True)
    assert ok is False
    assert err is not None
    assert err.startswith("FAIL:")


def test_run_batch_empty_dir(tmp_path: Path):
    cfg = load_config(overrides={"profile": "lite", "workers": 1})
    success, failed = run_batch(tmp_path, cfg)
    assert success == 0
    assert failed == 0


def test_run_batch_sequential(tmp_path: Path):
    (tmp_path / "a.pdf").write_bytes(b"%PDF")
    (tmp_path / "b.pdf").write_bytes(b"%PDF")
    cfg = load_config(overrides={"profile": "lite", "workers": 1})

    def _fake(pdf, config, out_dir=None, resume=True):
        return tmp_path / f"{pdf.stem}.md", tmp_path / f"{pdf.stem}.json"

    with patch("finreportparser.batch.runner.parse_pdf_to_files", side_effect=_fake):
        success, failed = run_batch(tmp_path, cfg, out_dir=str(tmp_path), resume=False)
    assert success == 2
    assert failed == 0


def test_run_batch_counts_failures(tmp_path: Path):
    (tmp_path / "ok.pdf").write_bytes(b"%PDF")
    (tmp_path / "bad.pdf").write_bytes(b"%PDF")
    cfg = load_config(overrides={"profile": "lite", "workers": 1})

    def _fake(pdf, config, out_dir=None, resume=True):
        if pdf.name == "bad.pdf":
            raise RuntimeError("nope")
        return tmp_path / "ok.md", tmp_path / "ok.json"

    with patch("finreportparser.batch.runner.parse_pdf_to_files", side_effect=_fake):
        success, failed = run_batch(tmp_path, cfg, resume=False)
    assert success == 1
    assert failed == 1

"""Batch runner tests with mocked parse."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from finreportparser.batch.runner import _process_single_pdf, _wait_for_server, run_batch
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


def test_run_batch_handles_uppercase_pdf_and_ignores_directories(tmp_path: Path):
    (tmp_path / "UPPER.PDF").write_bytes(b"%PDF")
    (tmp_path / "mixed.Pdf").write_bytes(b"%PDF")
    # macOS AppleDouble resource forks and hidden files are not real PDFs.
    (tmp_path / "._report.pdf").write_bytes(b"\x00\x05\x16\x07")
    (tmp_path / ".hidden.pdf").write_bytes(b"%PDF")
    (tmp_path / "folder.pdf").mkdir()
    (tmp_path / "readme.txt").write_text("not a PDF", encoding="utf-8")
    cfg = load_config(overrides={"profile": "lite", "resume": False})
    with patch(
        "finreportparser.batch.runner.parse_pdf_to_files", return_value=(tmp_path / "out.md", tmp_path / "out.json")
    ) as parse:
        assert run_batch(tmp_path, cfg) == (2, 0)
    assert {call.args[0].name for call in parse.call_args_list} == {"UPPER.PDF", "mixed.Pdf"}
    assert all(call.kwargs["resume"] is False for call in parse.call_args_list)


def test_inference_startup_failure_is_reported_without_processing():
    process = Mock(is_alive=Mock(return_value=False), exitcode=1)
    ready = Mock(wait=Mock(return_value=False))
    with pytest.raises(RuntimeError, match="exited before becoming ready"):
        _wait_for_server(process, ready)


def test_inference_startup_timeout():
    process = Mock(is_alive=Mock(return_value=True))
    ready = Mock(wait=Mock(return_value=False))
    with pytest.raises(TimeoutError, match="startup timeout"):
        _wait_for_server(process, ready, timeout=0)


def test_server_batch_waits_for_spawned_server_and_cleans_socket(tmp_path: Path):
    (tmp_path / "sample.pdf").write_bytes(b"%PDF")
    cfg = load_config(overrides={"profile": "lite", "inference_mode": "server"})
    sockets: list[Path] = []

    def parse_when_ready(pdf, config, **kwargs):
        socket_path = Path(config.inference_socket)
        sockets.append(socket_path)
        assert socket_path.is_socket()
        return tmp_path / "out.md", tmp_path / "out.json"

    with patch("finreportparser.batch.runner.parse_pdf_to_files", side_effect=parse_when_ready):
        assert run_batch(tmp_path, cfg) == (1, 0)
    assert len(sockets) == 1
    assert not sockets[0].exists()
    assert not sockets[0].parent.exists()


def test_failed_server_start_cleans_process_and_socket(tmp_path: Path):
    (tmp_path / "sample.pdf").write_bytes(b"%PDF")
    cfg = load_config(overrides={"profile": "lite", "inference_mode": "server"})
    context = Mock()
    process = context.Process.return_value
    process.pid = 123
    process.is_alive.side_effect = [True, False]

    with (
        patch("finreportparser.batch.runner.multiprocessing.get_context", return_value=context),
        patch("finreportparser.batch.runner._wait_for_server", side_effect=RuntimeError("startup failed")),
        patch("finreportparser.batch.runner.parse_pdf_to_files") as parse,
    ):
        with pytest.raises(RuntimeError, match="startup failed"):
            run_batch(tmp_path, cfg)

    parse.assert_not_called()
    process.terminate.assert_called_once()
    process.join.assert_called_once()
    socket_path = context.Process.call_args.kwargs["args"][0]
    assert not socket_path.parent.exists()

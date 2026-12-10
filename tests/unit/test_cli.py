"""CLI smoke tests (no real PDF parsing)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from finreportparser.cli import app
from finreportparser.config import Config, load_config

runner = CliRunner()


def test_doctor_exits_ok():
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "python:" in result.stdout
    assert "effective config" in result.stdout
    assert "finreportparser:" in result.stdout


def test_parse_missing_file():
    result = runner.invoke(app, ["parse", "/nonexistent/path.pdf"])
    assert result.exit_code == 1
    assert "file not found" in result.stdout.lower() or "file not found" in (result.stderr or "").lower()


def test_batch_missing_dir():
    result = runner.invoke(app, ["batch", "/nonexistent/dir"])
    assert result.exit_code == 1
    assert "directory not found" in result.stdout.lower() or "directory not found" in (result.stderr or "").lower()


def test_parse_success_mocked(tmp_path: Path):
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-1.4 fake")
    md = tmp_path / "out.md"
    js = tmp_path / "out.json"
    js.write_text('{"pages": [], "metrics": []}', encoding="utf-8")

    with patch("finreportparser.pipeline.orchestrator.parse_pdf_to_files", return_value=(str(md), str(js))):
        result = runner.invoke(
            app,
            ["parse", str(pdf), "--profile", "lite", "--out", str(tmp_path), "--no-resume"],
        )
    assert result.exit_code == 0
    assert "markdown:" in result.stdout
    assert "json:" in result.stdout
    assert "summary:" in result.stdout


def test_parse_no_strip_headers_footers_override(tmp_path: Path):
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-1.4 fake")
    md = tmp_path / "out.md"
    js = tmp_path / "out.json"
    js.write_text("{}", encoding="utf-8")
    captured: dict = {}

    def _fake_parse(pdf_path, config, **kwargs):
        captured["strip"] = config.strip_headers_footers
        return str(md), str(js)

    with patch("finreportparser.pipeline.orchestrator.parse_pdf_to_files", side_effect=_fake_parse):
        result = runner.invoke(
            app,
            [
                "parse",
                str(pdf),
                "--profile",
                "lite",
                "--out",
                str(tmp_path),
                "--no-resume",
                "--no-strip-headers-footers",
            ],
        )
    assert result.exit_code == 0
    assert captured.get("strip") is False


def test_batch_success_mocked(tmp_path: Path):
    with patch("finreportparser.batch.runner.run_batch", return_value=(2, 0)):
        result = runner.invoke(app, ["batch", str(tmp_path), "--mode", "fast"])
    assert result.exit_code == 0
    assert "2 ok" in result.stdout


def test_batch_partial_fail_exit_code(tmp_path: Path):
    with patch("finreportparser.batch.runner.run_batch", return_value=(1, 1)):
        result = runner.invoke(app, ["batch", str(tmp_path)])
    assert result.exit_code == 1
    assert "1 failed" in result.stdout


def test_batch_documented_profile_and_workers(tmp_path: Path):
    with patch("finreportparser.batch.runner.run_batch", return_value=(2, 0)) as mock_batch:
        result = runner.invoke(app, ["batch", str(tmp_path), "--profile", "balanced", "--workers", "2"])
    assert result.exit_code == 0
    config = mock_batch.call_args.args[1]
    assert config.mode == "balanced"
    assert config.workers == 2


def test_batch_reports_startup_failure(tmp_path: Path):
    with patch("finreportparser.batch.runner.run_batch", side_effect=RuntimeError("server failed")):
        result = runner.invoke(app, ["batch", str(tmp_path)])
    assert result.exit_code == 1
    assert "server failed" in result.stderr


@pytest.mark.parametrize("command", ["parse", "batch"])
@pytest.mark.parametrize("flags, expected_resume", [([], False), (["--resume"], True), (["--no-resume"], False)])
def test_cli_resume_respects_configuration(tmp_path: Path, command: str, flags: list[str], expected_resume: bool):
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF")
    config_path = tmp_path / "config.yaml"
    config_path.write_text("mode: fast\nresume: false\n", encoding="utf-8")

    def configured_load(overrides: dict) -> Config:
        return load_config(str(config_path), overrides=overrides)

    target = "finreportparser.pipeline.orchestrator.parse_pdf_to_files"
    result_value = (tmp_path / "output.md", tmp_path / "output.json")
    if command == "batch":
        target = "finreportparser.batch.runner.run_batch"
        result_value = (1, 0)

    with (
        patch("finreportparser.config.load_config", side_effect=configured_load),
        patch(target, return_value=result_value) as mocked,
    ):
        result = runner.invoke(
            app, [command, str(pdf if command == "parse" else tmp_path), "--profile", "lite", *flags]
        )
    assert result.exit_code == 0
    assert mocked.call_args.args[1].resume is expected_resume
    assert mocked.call_args.kwargs["resume"] is expected_resume


@pytest.mark.parametrize("flags, expected_sidecar", [([], True), (["--sidecar"], True), (["--no-sidecar"], False)])
def test_parse_explicit_sidecar_overrides_configuration(tmp_path: Path, flags: list[str], expected_sidecar: bool):
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF")
    config_path = tmp_path / "config.yaml"
    config_path.write_text("mode: fast\nsidecar: true\n", encoding="utf-8")

    def configured_load(overrides: dict) -> Config:
        return load_config(str(config_path), overrides=overrides)

    with (
        patch("finreportparser.config.load_config", side_effect=configured_load),
        patch(
            "finreportparser.pipeline.orchestrator.parse_pdf_to_files",
            return_value=(tmp_path / "output.md", tmp_path / "output.json"),
        ) as mocked,
    ):
        result = runner.invoke(app, ["parse", str(pdf), "--profile", "lite", *flags])
    assert result.exit_code == 0
    assert mocked.call_args.args[1].sidecar is expected_sidecar

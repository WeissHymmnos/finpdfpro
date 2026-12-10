"""Regression gate for the text-recall audit script."""

from pathlib import Path

import pytest

from scripts.audit_text_recall import audit_pdf, collect_pdfs, text_tokens

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def test_text_tokens_do_not_split_numbers():
    tokens = text_tokens("收益 114.6%，回撤 -5.2%")
    assert "114.6%" in tokens
    assert "14.6%" not in tokens
    assert "5.2%" in tokens


def test_audit_sample_digital_has_full_recall(tmp_path):
    pdf = FIXTURES / "sample_digital.pdf"
    if not pdf.is_file():
        pytest.skip("sample_digital.pdf missing")
    result = audit_pdf(pdf, profile="lite", out_dir=tmp_path)
    assert result["ok"] is True
    assert result["recall"] == 1.0
    assert result["missing"] == 0


def test_audit_broker_fixture_has_full_recall(tmp_path):
    pdf = FIXTURES / "broker" / "broker_02.pdf"
    if not pdf.is_file():
        pytest.skip("broker_02.pdf missing")
    result = audit_pdf(pdf, profile="lite", out_dir=tmp_path)
    assert result["ok"] is True
    assert result["recall"] == 1.0


def test_collect_pdfs_skips_hidden_and_empty(tmp_path):
    (tmp_path / "real.pdf").write_bytes(b"%PDF")
    (tmp_path / "._hidden.pdf").write_bytes(b"x")
    (tmp_path / "empty.pdf").write_bytes(b"")
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    assert [p.name for p in collect_pdfs([str(tmp_path)])] == ["real.pdf"]

"""Mistral cloud OCR: no local models, key from env only."""

from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

from finreportparser.config import load_config
from finreportparser.ocr.mistral_ocr import (
    MistralOcrEngine,
    document_from_mistral_payload,
    markdown_to_ocr_lines,
    mistral_api_key,
    parse_pdf_with_mistral,
    require_mistral_api_key,
)
from finreportparser.pipeline.orchestrator import parse_pdf
from finreportparser.profiles import PROFILES, resolve_profile


def test_require_key_when_unset(monkeypatch) -> None:
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.delenv("MISTRAL_OCR_API_KEY", raising=False)
    assert mistral_api_key() == ""
    with pytest.raises(RuntimeError, match="MISTRAL_API_KEY"):
        require_mistral_api_key()


def test_markdown_to_ocr_lines() -> None:
    lines = markdown_to_ocr_lines("# Title\n\nhello world\n")
    assert [line.text for line in lines] == ["# Title", "hello world"]


def test_document_from_mistral_payload() -> None:
    payload = {
        "model": "mistral-ocr-latest",
        "pages": [
            {"index": 0, "markdown": "page one", "dimensions": {"width": 100, "height": 200}},
            {"index": 1, "markdown": "page two"},
        ],
        "usage_info": {"pages_processed": 2},
    }
    doc = document_from_mistral_payload(payload, source="/tmp/demo.pdf")
    assert len(doc.pages) == 2
    assert doc.pages[0].page_num == 1
    assert doc.pages[0].blocks[0].text == "page one"
    assert doc.pipeline["document_backend"] == "mistral"
    assert doc.pipeline["pages_processed"] == 2


def test_profile_cloud() -> None:
    data = resolve_profile("cloud")
    assert data["document_backend"] == "mistral"
    assert data["ocr_backend"] == "mistral"
    assert data["allow_structure"] is False
    assert resolve_profile("mistral")["document_backend"] == "mistral"
    cfg = load_config(overrides={"profile": "cloud"})
    assert cfg.document_backend == "mistral"
    assert cfg.ocr_backend == "mistral"
    assert "cloud" in PROFILES


def test_engine_predict_uses_cloud_payload(monkeypatch) -> None:
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key-not-real")

    def fake_post(payload, *, timeout=180.0):
        assert payload["model"] == "mistral-ocr-latest"
        assert payload["document"]["type"] == "image_url"
        assert payload["document"]["image_url"].startswith("data:image/png;base64,")
        return {"pages": [{"index": 0, "markdown": "云端识别\n第二行"}]}

    monkeypatch.setattr("finreportparser.ocr.mistral_ocr._post_ocr", fake_post)
    img = Image.new("RGB", (16, 16), color=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    lines = MistralOcrEngine().predict(buf.getvalue())
    assert [line.text for line in lines] == ["云端识别", "第二行"]


def test_parse_pdf_document_backend_mistral(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key-not-real")
    pdf = tmp_path / "demo.pdf"
    pdf.write_bytes(b"%PDF-1.4 minimal")

    def fake_ocr(pdf_bytes, *, model=None):
        assert pdf_bytes.startswith(b"%PDF")
        return {"pages": [{"index": 0, "markdown": "cloud page"}]}

    monkeypatch.setattr("finreportparser.ocr.mistral_ocr.ocr_pdf_bytes", fake_ocr)
    cfg = load_config(overrides={"profile": "cloud"})
    doc = parse_pdf(pdf, cfg)
    assert doc.pages[0].blocks[0].text == "cloud page"
    assert doc.pipeline["document_backend"] == "mistral"


def test_parse_pdf_with_mistral_reads_file(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key-not-real")
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"%PDF-1.4 x")
    monkeypatch.setattr(
        "finreportparser.ocr.mistral_ocr.ocr_pdf_bytes",
        lambda data, *, model=None: {"pages": [{"markdown": "ok"}]},
    )
    doc = parse_pdf_with_mistral(pdf)
    assert doc.pages[0].blocks[0].text == "ok"


@pytest.mark.parametrize("payload", [{}, {"error": "rejected"}, {"pages": []}, {"pages": [None]}, {"pages": [{}]}])
def test_malformed_cloud_response_does_not_succeed_with_empty_document(payload):
    with pytest.raises(RuntimeError, match="Mistral OCR response"):
        document_from_mistral_payload(payload, source="demo.pdf")


def test_blank_cloud_page_is_valid():
    doc = document_from_mistral_payload({"pages": [{"markdown": "  \n"}]}, source="demo.pdf")
    assert len(doc.pages) == 1
    assert doc.pages[0].classification.value == "blank"
    assert doc.pages[0].blocks == []


def test_engine_surfaces_cloud_error_response(monkeypatch):
    monkeypatch.setattr("finreportparser.ocr.mistral_ocr.ocr_image_bytes", lambda *args, **kwargs: {"error": "failed"})
    with pytest.raises(RuntimeError, match="no pages"):
        MistralOcrEngine().predict(b"image")


def test_page_cap_limits_pdf_before_upload(tmp_path, monkeypatch):
    import pymupdf as fitz

    pdf = tmp_path / "three-pages.pdf"
    with fitz.open() as source:
        for n in range(3):
            source.new_page().insert_text((50, 50), f"Page {n + 1}")
        source.save(pdf)

    def fake_ocr(pdf_bytes, *, model=None):
        with fitz.open(stream=pdf_bytes, filetype="pdf") as uploaded:
            assert len(uploaded) == 1
            assert "Page 1" in uploaded[0].get_text()
        return {"pages": [{"index": 0, "markdown": "Page 1"}]}

    monkeypatch.setattr("finreportparser.ocr.mistral_ocr.ocr_pdf_bytes", fake_ocr)
    result = parse_pdf_with_mistral(pdf, max_pages=1)
    assert len(result.pages) == 1
    with fitz.open(pdf) as original:
        assert len(original) == 3


def test_invalid_image_is_not_uploaded_as_png(monkeypatch):
    from finreportparser.ocr.mistral_ocr import ocr_image_bytes

    with patch("finreportparser.ocr.mistral_ocr._post_ocr") as post:
        with pytest.raises(OSError):
            ocr_image_bytes(b"not an image")
    post.assert_not_called()


def test_whitespace_primary_key_uses_alias(monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", "  ")
    monkeypatch.setenv("MISTRAL_OCR_API_KEY", " alias-key ")
    assert mistral_api_key() == "alias-key"


def test_http_error_response_is_closed(monkeypatch):
    from urllib.error import HTTPError

    from finreportparser.ocr.mistral_ocr import _post_ocr

    monkeypatch.setenv("MISTRAL_API_KEY", "test-key-not-real")
    response_body = io.BytesIO(b"bad request")
    error = HTTPError("https://example.invalid/v1/ocr", 400, "Bad Request", {}, response_body)
    with patch("finreportparser.ocr.mistral_ocr.urlopen", side_effect=error):
        with pytest.raises(RuntimeError, match="HTTP 400: bad request"):
            _post_ocr({})
    assert response_body.closed

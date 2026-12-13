import pymupdf as fitz
import pytest

from finreportparser.config import load_config
from finreportparser.extract.pdf_text import EncryptedPdfError
from finreportparser.pipeline.orchestrator import parse_pdf, parse_pdf_to_files


@pytest.fixture
def synthetic_pdf(tmp_path):
    pdf_path = tmp_path / "test.pdf"
    doc = fitz.open()
    page = doc.new_page()
    font = fitz.Font("cjk")
    page.insert_font(fontname="cjk", fontbuffer=font.buffer)
    page.insert_text((72, 72), "归母净利润同比增长", fontname="cjk", fontsize=12)
    doc.save(pdf_path)
    doc.close()
    return pdf_path


@pytest.fixture
def encrypted_pdf(tmp_path):
    pdf_path = tmp_path / "encrypted.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Secret", fontsize=12)
    doc.save(pdf_path, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="user")
    doc.close()
    return pdf_path


def test_parse_pdf_fast_mode(synthetic_pdf, tmp_path):
    config = load_config(overrides={"mode": "fast", "out_dir": str(tmp_path / "out")})
    doc_result = parse_pdf(synthetic_pdf, config)

    assert doc_result.metadata.title == "test"
    assert len(doc_result.pages) == 1
    assert len(doc_result.pages[0].blocks) > 0
    assert "归母净利润同比增长" in doc_result.pages[0].blocks[0].text


def test_parse_pdf_to_files(synthetic_pdf, tmp_path):
    config = load_config(overrides={"mode": "fast", "out_dir": str(tmp_path / "out")})
    md_path, json_path = parse_pdf_to_files(synthetic_pdf, config)

    assert md_path.exists()
    assert json_path.exists()
    assert "归母净利润同比增长" in md_path.read_text(encoding="utf-8")


def test_encrypted_pdf_raises_error(encrypted_pdf, tmp_path):
    config = load_config(overrides={"mode": "fast", "out_dir": str(tmp_path / "out")})
    with pytest.raises(EncryptedPdfError):
        parse_pdf(encrypted_pdf, config)


def test_cache_resume(synthetic_pdf, tmp_path):
    config = load_config(overrides={"mode": "fast", "out_dir": str(tmp_path / "out"), "resume": True})

    doc1 = parse_pdf(synthetic_pdf, config)

    doc2 = parse_pdf(synthetic_pdf, config)

    assert doc1.pages[0].blocks[0].text == doc2.pages[0].blocks[0].text

    cache_dir = tmp_path / "out" / "test" / ".cache"
    assert cache_dir.exists()
    assert len(list(cache_dir.glob("*.json"))) == 1


def test_gc_skipped_for_lite(synthetic_pdf, tmp_path, monkeypatch):
    called = False

    def mock_gc_collect():
        nonlocal called
        called = True

    monkeypatch.setattr("finreportparser.utils.memory.gc.collect", mock_gc_collect)
    config = load_config(overrides={"mode": "fast", "out_dir": str(tmp_path / "out")})
    parse_pdf(synthetic_pdf, config)

    # Lite/fast loads no models; per-page collection is pure overhead.
    assert not called


def test_gc_called_for_heavy_mode(synthetic_pdf, tmp_path, monkeypatch):
    called = False

    def mock_gc_collect():
        nonlocal called
        called = True

    monkeypatch.setattr("finreportparser.utils.memory.gc.collect", mock_gc_collect)
    config = load_config(overrides={"mode": "balanced", "out_dir": str(tmp_path / "out")})
    parse_pdf(synthetic_pdf, config)

    assert called


def test_blank_page_skips_render_full_page(tmp_path, monkeypatch):
    from finreportparser.extract.pdf_images import render_full_page

    blank_pdf = tmp_path / "blank.pdf"
    doc = fitz.open()
    doc.new_page()
    doc.save(blank_pdf)
    doc.close()

    render_count = 0
    original_render = render_full_page

    def spy_render_full_page(page, max_edge=768, dpi=150):
        nonlocal render_count
        render_count += 1
        return original_render(page, max_edge=max_edge, dpi=dpi)

    monkeypatch.setattr("finreportparser.pipeline.orchestrator.render_full_page", spy_render_full_page)

    config = load_config(overrides={"mode": "max-quality", "out_dir": str(tmp_path / "out"), "resume": False})

    parse_pdf(blank_pdf, config)

    assert render_count == 0


def test_render_full_page_cached_when_both_active(synthetic_pdf, tmp_path, monkeypatch):
    from finreportparser.extract.pdf_images import render_full_page
    from finreportparser.pipeline.page_router import RouteDecision
    from finreportparser.types import PageClass

    monkeypatch.setattr(
        "finreportparser.pipeline.orchestrator.route_page",
        lambda *args, **kwargs: RouteDecision(
            run_ocr=True, run_structure=True, run_vlm=False, page_class=PageClass.MIXED
        ),
    )

    class MockPaddleOcrEngine:
        def __init__(self, *args, **kwargs):
            pass

        def predict(self, img_bytes):
            return []

        def unload(self):
            pass

    monkeypatch.setattr("finreportparser.ocr.paddle_ocr.PaddleOcrEngine", MockPaddleOcrEngine)

    class MockPaddleStructureExtractor:
        def __init__(self, *args, **kwargs):
            pass

        def extract_table(self, img_bytes):
            return "mock table"

        def unload(self):
            pass

    monkeypatch.setattr("finreportparser.ocr.structure.PaddleStructureExtractor", MockPaddleStructureExtractor)

    render_count = 0
    original_render = render_full_page

    def spy_render_full_page(page, max_edge=768, dpi=150):
        nonlocal render_count
        render_count += 1
        return original_render(page, max_edge=max_edge, dpi=dpi)

    monkeypatch.setattr("finreportparser.pipeline.orchestrator.render_full_page", spy_render_full_page)

    config = load_config(
        overrides={"mode": "max-quality", "table_backend": "paddle", "out_dir": str(tmp_path / "out"), "resume": False}
    )

    parse_pdf(synthetic_pdf, config)

    assert render_count == 1


def test_shared_cache_dir_does_not_leak_other_documents(tmp_path):
    """A user-provided shared cache_dir must not mix pages from another PDF."""
    pdf_a = tmp_path / "a.pdf"
    pdf_b = tmp_path / "b.pdf"
    for path, text in ((pdf_a, "ALPHA document body"), (pdf_b, "BETA document body")):
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((72, 72), text, fontsize=12)
        doc.save(path)
        doc.close()

    shared_cache = tmp_path / "shared-cache"
    cfg = load_config(
        overrides={
            "mode": "fast",
            "out_dir": str(tmp_path / "out"),
            "cache_dir": str(shared_cache),
            "resume": True,
        }
    )
    doc_a = parse_pdf(pdf_a, cfg, resume=True)
    doc_b = parse_pdf(pdf_b, cfg, resume=True)

    text_a = "\n".join(b.text or "" for p in doc_a.pages for b in p.blocks)
    text_b = "\n".join(b.text or "" for p in doc_b.pages for b in p.blocks)
    assert "ALPHA" in text_a and "BETA" not in text_a
    assert "BETA" in text_b and "ALPHA" not in text_b
    assert len(doc_a.pages) == 1 and len(doc_b.pages) == 1


def test_balanced_survives_missing_optional_structure_backend(tmp_path):
    """A table page must not abort balanced when Paddle isn't installed."""
    from pathlib import Path

    from finreportparser.config import load_config
    from finreportparser.pipeline.orchestrator import parse_pdf

    pdf = Path(__file__).resolve().parents[1] / "fixtures" / "sample_digital.pdf"
    cfg = load_config(
        overrides={
            "profile": "balanced",
            "out_dir": str(tmp_path / "out"),
            "cache_dir": str(tmp_path / "cache"),
            "resume": False,
            "max_pages": 2,
        }
    )
    doc = parse_pdf(pdf, cfg, resume=False)
    assert doc.pages
    assert any((b.text or "").strip() for p in doc.pages for b in p.blocks)


def test_optional_structure_error_classification() -> None:
    from finreportparser.pipeline.orchestrator import _is_optional_structure_error

    assert _is_optional_structure_error(ModuleNotFoundError("x", name="rapid_table")) is True
    assert _is_optional_structure_error(ImportError("PaddleOCR structure is unavailable")) is True
    assert _is_optional_structure_error(ImportError("cannot import name prefer_challenger_table_set")) is False


def test_structure_backend_factory_rapidtable() -> None:
    from finreportparser.ocr.rapid_table import RapidTableExtractor
    from finreportparser.pipeline.orchestrator import create_structure_extractor

    assert isinstance(create_structure_extractor("rapidtable"), RapidTableExtractor)

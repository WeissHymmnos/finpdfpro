import tempfile
from pathlib import Path

import pymupdf as fitz
import pytest

from finreportparser.extract.pdf_text import CorruptPdfError, EncryptedPdfError, extract_document_text


def test_extract_digital_pdf():
    with tempfile.TemporaryDirectory() as tmpdir:
        p = Path(tmpdir) / "cn.pdf"
        doc = fitz.open()
        page = doc.new_page()
        font = fitz.Font("cjk")
        page.insert_font(fontname="cjk", fontbuffer=font.buffer)
        page.insert_text((72, 72), "归母净利润同比增长", fontname="cjk", fontsize=12)
        doc.save(p)
        doc.close()

        pages = extract_document_text(p)
        print(pages[0].blocks)
        assert len(pages) == 1
        assert any("归母" in (b.text or "") for b in pages[0].blocks)
        assert not pages[0].needs_ocr


def test_extract_english_pdf_does_not_force_ocr():
    """Pure English academic text must keep the text layer (not needs_ocr)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        p = Path(tmpdir) / "en.pdf"
        doc = fitz.open()
        page = doc.new_page()
        long_text = ("This is a test with no Chinese characters but it is long enough. ") * 5
        page.insert_text((72, 72), long_text, fontsize=12)
        doc.save(p)
        doc.close()

        pages = extract_document_text(p)
        assert len(pages) == 1
        assert pages[0].needs_ocr is False
        assert any("test" in (b.text or "").lower() for b in pages[0].blocks)


def test_english_table_pdf_yields_table_blocks_via_parse_pdf():
    """Regression: English multi-column table must become TABLE under lite (not skipped by needs_ocr)."""
    from finreportparser.config import load_config
    from finreportparser.pipeline.orchestrator import parse_pdf
    from finreportparser.types import BlockType

    with tempfile.TemporaryDirectory() as tmpdir:
        p = Path(tmpdir) / "en_table.pdf"
        doc = fitz.open()
        page = doc.new_page()
        # Two rows of multi-column numeric-ish table using positioned text
        headers = ["Market", "ETF", "Ticker", "CAP"]
        row1 = ["US", "SPY", "SPY", "40720"]
        row2 = ["China", "CSI300", "510300", "12214"]
        y = 100
        for i, h in enumerate(headers):
            page.insert_text((50 + i * 100, y), h, fontsize=11)
        y = 120
        for i, h in enumerate(row1):
            page.insert_text((50 + i * 100, y), h, fontsize=11)
        y = 140
        for i, h in enumerate(row2):
            page.insert_text((50 + i * 100, y), h, fontsize=11)
        doc.save(p)
        doc.close()

        # needs_ocr must stay false on English
        pages = extract_document_text(p)
        assert pages[0].needs_ocr is False

        out = Path(tmpdir) / "out"
        cfg = load_config(
            overrides={
                "profile": "lite",
                "resume": False,
                "out_dir": str(out),
                "cache_dir": str(out / ".cache"),
            }
        )
        result = parse_pdf(p, cfg, out_dir=out, resume=False)
        tables = [b for pg in result.pages for b in pg.blocks if b.type == BlockType.TABLE and b.text]
        assert tables, "expected at least one text-layer TABLE on English PDF"
        blob = "\n".join(t.text or "" for t in tables)
        assert "Market" in blob or "SPY" in blob or "US" in blob


def test_extract_garbled_replacement_chars_need_ocr():
    with tempfile.TemporaryDirectory() as tmpdir:
        p = Path(tmpdir) / "garbled.pdf"
        doc = fitz.open()
        page = doc.new_page()
        # Heavy U+FFFD / private-use markers → real encoding corruption
        garbled = ("\ufffd" * 40) + "归母净利润" + ("\ufffd" * 40)
        font = fitz.Font("cjk")
        page.insert_font(fontname="cjk", fontbuffer=font.buffer)
        page.insert_text((72, 72), garbled, fontname="cjk", fontsize=12)
        doc.save(p)
        doc.close()

        pages = extract_document_text(p)
        assert len(pages) == 1
        # If pymupdf stores the replacement chars, needs_ocr should fire
        if "\ufffd" in "\n".join(b.text or "" for b in pages[0].blocks):
            assert pages[0].needs_ocr


def test_encrypted_pdf():
    with tempfile.TemporaryDirectory() as tmpdir:
        p = Path(tmpdir) / "encrypted.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((72, 72), "Secret", fontsize=12)
        doc.save(p, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="owner")
        doc.close()

        with pytest.raises(EncryptedPdfError):
            extract_document_text(p)


def test_corrupt_pdf():
    with tempfile.TemporaryDirectory() as tmpdir:
        p = Path(tmpdir) / "corrupt.pdf"
        p.write_text("This is not a PDF file")

        with pytest.raises(CorruptPdfError):
            extract_document_text(p)


def test_empty_pdf_raises_clear_error(tmp_path):
    from finreportparser.extract.pdf_text import CorruptPdfError, open_pdf

    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    try:
        with open_pdf(empty):
            pass
    except CorruptPdfError as exc:
        assert "empty" in str(exc).lower()
    else:
        raise AssertionError("empty PDF must raise CorruptPdfError")

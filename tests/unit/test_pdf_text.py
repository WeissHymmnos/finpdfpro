import fitz
import pytest
from pathlib import Path
import tempfile

from finreportparser.extract.pdf_text import (
    extract_document_text,
    EncryptedPdfError,
    CorruptPdfError
)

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

def test_extract_garbled_pdf():
    with tempfile.TemporaryDirectory() as tmpdir:
        p = Path(tmpdir) / "garbled.pdf"
        doc = fitz.open()
        page = doc.new_page()
        # Insert some text that will trigger garbled detection
        # e.g., lots of replacement characters or non-CJK when CJK is expected
        long_text = (
            "This is a test with no Chinese characters but it is long enough "
            "to trigger the check. "
        ) * 5
        page.insert_text((72, 72), long_text, fontsize=12)
        doc.save(p)
        doc.close()

        pages = extract_document_text(p)
        assert len(pages) == 1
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

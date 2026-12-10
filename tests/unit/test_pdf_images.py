import io
from pathlib import Path

import pymupdf as fitz
import pytest
from PIL import Image

from finreportparser.extract.pdf_images import (
    extract_document_images,
    extract_page_images,
    render_full_page,
    render_page_region,
)
from finreportparser.types import BBox, ImageRegion


@pytest.fixture
def pdf_with_image(tmp_path: Path) -> Path:
    img = Image.new("RGB", (400, 300), "red")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)

    pdf_path = tmp_path / "test_with_image.pdf"
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_image(
        fitz.Rect(50, 50, 250, 200),
        stream=buf.getvalue(),
    )
    doc.save(str(pdf_path))
    doc.close()
    return pdf_path


@pytest.fixture
def pdf_no_image(tmp_path: Path) -> Path:
    pdf_path = tmp_path / "test_no_image.pdf"
    doc = fitz.open()
    doc.new_page(width=612, height=792)
    doc.save(str(pdf_path))
    doc.close()
    return pdf_path


class TestExtractPageImages:
    def test_extracts_embedded_image(self, pdf_with_image: Path):
        doc = fitz.open(str(pdf_with_image))
        try:
            page = doc[0]
            regions = extract_page_images(page, 0)
            assert len(regions) >= 1
            for r in regions:
                assert isinstance(r, ImageRegion)
                assert r.bbox is not None
                assert r.bbox.x0 < r.bbox.x1
                assert r.bbox.y0 < r.bbox.y1
        finally:
            doc.close()

    def test_image_bytes_resized(self, pdf_with_image: Path):
        doc = fitz.open(str(pdf_with_image))
        try:
            page = doc[0]
            regions = extract_page_images(page, 0, max_edge=768)
            assert len(regions) >= 1
            for r in regions:
                if r.image_bytes is not None:
                    img = Image.open(io.BytesIO(r.image_bytes))
                    w, h = img.size
                    assert max(w, h) <= 768
        finally:
            doc.close()

    def test_no_images_returns_empty(self, pdf_no_image: Path):
        doc = fitz.open(str(pdf_no_image))
        try:
            page = doc[0]
            regions = extract_page_images(page, 0)
            assert regions == []
        finally:
            doc.close()


class TestRenderPageRegion:
    def test_renders_region(self, pdf_with_image: Path):
        doc = fitz.open(str(pdf_with_image))
        try:
            page = doc[0]
            bbox = BBox(x0=50, y0=50, x1=250, y1=200)
            img_bytes = render_page_region(page, bbox, max_edge=768, dpi=150)
            assert isinstance(img_bytes, bytes)
            assert len(img_bytes) > 0
            img = Image.open(io.BytesIO(img_bytes))
            assert max(img.size) <= 768
        finally:
            doc.close()

    def test_small_region_no_upscale(self, pdf_with_image: Path):
        doc = fitz.open(str(pdf_with_image))
        try:
            page = doc[0]
            bbox = BBox(x0=50, y0=50, x1=60, y1=60)
            img_bytes = render_page_region(page, bbox, max_edge=768, dpi=72)
            img = Image.open(io.BytesIO(img_bytes))
            assert max(img.size) <= 768
        finally:
            doc.close()


class TestRenderFullPage:
    def test_renders_full_page(self, pdf_no_image: Path):
        doc = fitz.open(str(pdf_no_image))
        try:
            page = doc[0]
            img_bytes = render_full_page(page, max_edge=768, dpi=150)
            assert isinstance(img_bytes, bytes)
            img = Image.open(io.BytesIO(img_bytes))
            assert max(img.size) <= 768
        finally:
            doc.close()


class TestExtractDocumentImages:
    def test_extracts_from_document(self, pdf_with_image: Path):
        result = extract_document_images(pdf_with_image)
        assert isinstance(result, dict)
        assert 0 in result
        assert len(result[0]) >= 1

    def test_empty_document(self, pdf_no_image: Path):
        result = extract_document_images(pdf_no_image)
        assert result == {}

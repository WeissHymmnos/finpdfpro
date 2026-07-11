import tempfile
from pathlib import Path
import fitz
from finreportparser.extract.toc import extract_toc
from finreportparser.pipeline.orchestrator import parse_pdf
from finreportparser.config import load_config

def test_extract_toc_no_bookmarks():
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = Path(tmpdir) / "no_toc.pdf"
        doc = fitz.open()
        doc.new_page()
        doc.save(str(pdf_path))
        doc.close()
        
        toc = extract_toc(pdf_path)
        assert toc == []

def test_extract_toc_with_bookmarks():
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = Path(tmpdir) / "with_toc.pdf"
        doc = fitz.open()
        doc.new_page()
        doc.new_page()
        doc.set_toc([
            [1, "Chapter 1", 1],
            [2, "Section 1.1", 1],
            [3, "Subsection 1.1.1", 2],
        ])
        doc.save(str(pdf_path))
        doc.close()
        
        toc = extract_toc(pdf_path)
        assert len(toc) == 3
        assert toc[0].level == 1
        assert toc[0].title == "Chapter 1"
        assert toc[0].page == 1
        assert toc[1].level == 2
        assert toc[1].title == "Section 1.1"
        assert toc[1].page == 1
        assert toc[2].level == 3
        assert toc[2].title == "Subsection 1.1.1"
        assert toc[2].page == 2

def test_orchestrator_populates_toc():
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = Path(tmpdir) / "test_doc.pdf"
        doc = fitz.open()
        doc.new_page()
        doc.set_toc([
            [1, "Introduction", 1],
        ])
        doc.save(str(pdf_path))
        doc.close()
        
        config = load_config(overrides={
            "mode": "fast",
            "out_dir": tmpdir,
            "cache_dir": str(Path(tmpdir) / "cache")
        })
        result = parse_pdf(pdf_path, config=config)
        
        assert len(result.toc) == 1
        assert result.toc[0].level == 1
        assert result.toc[0].title == "Introduction"
        assert result.toc[0].page == 1

def test_toc_rendering_in_markdown_and_json():
    from finreportparser.output.markdown import render_markdown
    from finreportparser.output.json_writer import render_json
    from finreportparser.types import DocumentResult, DocumentMetadata, QualityMode, PageResult, TocEntry
    import json

    doc = DocumentResult(
        metadata=DocumentMetadata(title="TOC Test", source="test.pdf", mode=QualityMode.FAST),
        pages=[PageResult(page_num=1)],
        toc=[
            TocEntry(level=1, title="Chapter 1", page=1),
            TocEntry(level=2, title="Section 1.1", page=1),
        ]
    )
    
    md = render_markdown(doc)
    assert "## 目录" in md
    assert "- [Chapter 1](#page-1)" in md
    assert "  - [Section 1.1](#page-1)" in md
    
    js = render_json(doc)
    data = json.loads(js)
    assert "toc" in data
    assert len(data["toc"]) == 2
    assert data["toc"][0]["title"] == "Chapter 1"

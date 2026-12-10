import json
import tempfile
from pathlib import Path

from finreportparser.output import write_document
from finreportparser.types import BlockType, DocumentMetadata, DocumentResult, PageBlock, PageResult, QualityMode


def test_write_document_default():
    with tempfile.TemporaryDirectory() as tmpdir:
        out_dir = Path(tmpdir)
        doc = DocumentResult(
            metadata=DocumentMetadata(title="测试标题", source="test.pdf", mode=QualityMode.FAST),
            pages=[
                PageResult(
                    page_num=1,
                    blocks=[
                        PageBlock(type=BlockType.TEXT, text="第一页内容"),
                        PageBlock(type=BlockType.TABLE, text="| col1 | col2 |\n|---|---|\n| val1 | val2 |"),
                    ],
                ),
                PageResult(page_num=2, blocks=[PageBlock(type=BlockType.TEXT, text="第二页内容")]),
            ],
        )

        md_path, json_path = write_document(doc, out_dir, stem="test_doc")

        assert md_path.exists()
        assert json_path.exists()

        assert md_path == out_dir / "test_doc" / "test_doc.md"
        assert json_path == out_dir / "test_doc" / "test_doc.json"

        md_content = md_path.read_text(encoding="utf-8")
        assert "title: 测试标题" in md_content
        assert "source: test.pdf" in md_content
        assert "mode: fast" in md_content
        assert "<!-- page: 1 -->" in md_content
        assert "第一页内容" in md_content
        assert "| col1 | col2 |" in md_content
        assert "<!-- page: 2 -->" in md_content
        assert "第二页内容" in md_content

        json_data = json.loads(json_path.read_text(encoding="utf-8"))
        assert json_data["metadata"]["title"] == "测试标题"
        assert json_data["metadata"]["source"] == "test.pdf"
        assert len(json_data["pages"]) == 2
        assert json_data["pages"][0]["blocks"][0]["text"] == "第一页内容"


def test_write_document_sidecar():
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        pdf_path = tmp_path / "some_report.pdf"
        pdf_path.touch()

        doc = DocumentResult(
            metadata=DocumentMetadata(title="Sidecar Test", source="some_report.pdf", mode=QualityMode.BALANCED),
            pages=[PageResult(page_num=1, blocks=[PageBlock(type=BlockType.TEXT, text="Sidecar content")])],
        )

        md_path, json_path = write_document(doc, out_dir=tmp_path, sidecar=True, pdf_path=pdf_path)

        assert md_path.exists()
        assert json_path.exists()

        assert md_path == tmp_path / "some_report.md"
        assert json_path == tmp_path / "some_report.json"

        md_content = md_path.read_text(encoding="utf-8")
        assert "title: Sidecar Test" in md_content
        assert "<!-- page: 1 -->" in md_content
        assert "Sidecar content" in md_content


def test_atomic_write_keeps_previous_file_on_failure(monkeypatch):
    """A failed write must not truncate the previously published document."""
    from finreportparser.output import _atomic_write_text

    with tempfile.TemporaryDirectory() as tmpdir:
        target = Path(tmpdir) / "report.md"
        target.write_text("previous complete output", encoding="utf-8")

        def boom(fd):
            raise OSError("disk full")

        monkeypatch.setattr("finreportparser.output.os.fsync", boom)
        try:
            _atomic_write_text(target, "new partial content")
        except OSError:
            pass
        assert target.read_text(encoding="utf-8") == "previous complete output"
        assert not list(Path(tmpdir).glob(".report.md.*.tmp"))


def test_atomic_write_leaves_no_temp_files():
    from finreportparser.output import _atomic_write_text

    with tempfile.TemporaryDirectory() as tmpdir:
        target = Path(tmpdir) / "nested" / "report.md"
        _atomic_write_text(target, "complete")
        assert target.read_text(encoding="utf-8") == "complete"
        assert not list(Path(tmpdir).rglob("*.tmp"))


def test_write_document_rejects_parent_directory_stem():
    """A PDF named '..pdf' must not write outside out_dir."""
    with tempfile.TemporaryDirectory() as tmpdir:
        out_dir = Path(tmpdir) / "out"
        doc = DocumentResult(
            metadata=DocumentMetadata(title="T", source="..pdf", mode=QualityMode.FAST),
            pages=[PageResult(page_num=1, blocks=[PageBlock(type=BlockType.TEXT, text="body")])],
        )
        md_path, json_path = write_document(doc, out_dir, stem="..")
        assert md_path == out_dir / "document" / "document.md"
        assert json_path == out_dir / "document" / "document.json"
        assert md_path.exists() and json_path.exists()
        assert not (Path(tmpdir) / "...md").exists()

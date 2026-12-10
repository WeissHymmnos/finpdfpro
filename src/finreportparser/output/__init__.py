import os
import tempfile
from pathlib import Path

from finreportparser.output.json_writer import render_json
from finreportparser.output.markdown import render_markdown
from finreportparser.types import DocumentResult


def write_document(
    doc: DocumentResult,
    out_dir: Path,
    stem: str | None = None,
    sidecar: bool = False,
    pdf_path: Path | None = None,
    *,
    strip_headers_footers: bool = True,
    append_text_layer: bool = False,
) -> tuple[Path, Path]:
    if not stem:
        if pdf_path:
            stem = pdf_path.stem
        else:
            stem = Path(doc.metadata.source).stem
    stem = _safe_stem(stem)

    if sidecar:
        if pdf_path:
            target_dir = pdf_path.parent
        else:
            source_path = Path(doc.metadata.source)
            if source_path.parent != Path("."):
                target_dir = source_path.parent
            else:
                target_dir = out_dir
    else:
        target_dir = out_dir / stem

    target_dir.mkdir(parents=True, exist_ok=True)

    md_path = target_dir / f"{stem}.md"
    json_path = target_dir / f"{stem}.json"

    text_dump = None
    if append_text_layer and pdf_path is not None:
        try:
            import pymupdf as fitz

            with fitz.open(pdf_path) as fdoc:
                text_dump = "\n".join(p.get_text("text") or "" for p in fdoc)
        except Exception:
            text_dump = None

    md_content = render_markdown(
        doc,
        strip_headers_footers=strip_headers_footers,
        append_text_layer=append_text_layer,
        text_layer_dump=text_dump,
    )
    json_content = render_json(doc)

    _atomic_write_text(md_path, md_content)
    _atomic_write_text(json_path, json_content)

    return md_path, json_path


def _safe_stem(stem: str) -> str:
    """Keep an output path component inside the requested directory.

    A PDF named ``..pdf`` has stem ``..``; joining it would write into the
    parent of ``out_dir``. Flatten separators and reject dot segments.
    """
    name = Path(str(stem).replace("\\", "/")).name
    if name in ("", ".", ".."):
        return "document"
    return name


def _atomic_write_text(path: Path, content: str) -> None:
    """Publish *content* atomically so a crash never leaves a truncated file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as fh:
            temp_path = Path(fh.name)
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        temp_path.replace(path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)

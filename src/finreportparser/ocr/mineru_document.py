"""Full-document MinerU CLI adapter (real ``mineru`` package).

Used when ``document_backend=mineru``. Invokes the official CLI with
``-b pipeline`` (CPU-compatible) and returns markdown for fusion into
DocumentResult. Requires ``mineru`` on PATH and compatible transformers.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)


def find_mineru_cli() -> str | None:
    cli = shutil.which("mineru") or shutil.which("magic-pdf")
    if cli:
        return cli
    cand = Path(sys.executable).parent / "mineru"
    return str(cand) if cand.is_file() else None


def parse_pdf_with_mineru(
    pdf_path: Path | str,
    *,
    method: str = "auto",
    backend: str = "pipeline",
    timeout_s: int = 900,
    cache_dir: Path | str | None = None,
    content_hash: str | None = None,
) -> str:
    """Run real MinerU CLI and return markdown text.

    Optional ``cache_dir`` + ``content_hash`` stores/reuses CLI output so
    repeated parses of the same PDF bytes skip re-invocation (still the real
    MinerU markdown, not a mock).

    Raises RuntimeError if CLI missing or fails (and cache miss).
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.is_file():
        raise FileNotFoundError(pdf_path)

    cache_path: Path | None = None
    if cache_dir and content_hash:
        cache_path = Path(cache_dir) / f"mineru_{content_hash[:24]}_{method}_{backend}.md"
        if cache_path.is_file() and cache_path.stat().st_size > 0:
            logger.info("MinerU cache hit %s", cache_path.name)
            return cache_path.read_text(encoding="utf-8", errors="replace")

    cli = find_mineru_cli()
    if not cli:
        raise RuntimeError(
            "mineru CLI not found. Install with: pip install 'mineru' and pin transformers~=4.57 for pipeline models."
        )
    with tempfile.TemporaryDirectory(prefix="mineru_doc_") as td:
        out = Path(td)
        if Path(cli).name == "mineru":
            cmd = [
                cli,
                "-p",
                str(pdf_path),
                "-o",
                str(out),
                "-b",
                backend,
                "-m",
                method,
            ]
        else:
            cmd = [cli, "-p", str(pdf_path), "-o", str(out), "-m", method]
        logger.info("Running MinerU: %s", " ".join(cmd))
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
        if r.returncode != 0:
            raise RuntimeError(f"mineru failed rc={r.returncode}: {(r.stderr or r.stdout or '')[-1200:]}")
        mds = list(out.rglob("*.md"))
        if not mds:
            raise RuntimeError("mineru produced no markdown output")
        mds.sort(key=lambda p: p.stat().st_size, reverse=True)
        text = mds[0].read_text(encoding="utf-8", errors="replace")
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(text, encoding="utf-8")
    return text

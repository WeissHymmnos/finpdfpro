"""MinerU table backend adapter.

Inspired by MinerU's dual CLI surface:
- modern: ``mineru`` (package rename from magic-pdf)
- legacy: ``magic-pdf``

We shell out so FinReportParser stays Apache-2.0 clean and never vendors
MinerU sources. Prefer ``table_backend: mineru`` only when the CLI is installed.
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from finreportparser.ocr.base import BaseTableExtractor

logger = logging.getLogger(__name__)


def _find_mineru_cli() -> str | None:
    for name in ("mineru", "magic-pdf"):
        path = shutil.which(name)
        if path:
            return path
    return None


class MinerUTableExtractor(BaseTableExtractor):
    """Optional heavy table path via MinerU subprocess (Marker/MinerU style backend swap)."""

    estimated_ram_gb: float = 4.0

    def __init__(self) -> None:
        cli = _find_mineru_cli()
        if not cli:
            raise RuntimeError(
                "MinerU is not installed or not in PATH. "
                "Install with `pip install mineru` (CLI: mineru) or legacy `magic-pdf`, "
                "or use table_backend=paddle."
            )
        self._cli: str = cli
        self._cli_name = Path(self._cli).name

    def extract_table(self, image: bytes | Path | Image.Image) -> str:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_dir_path = Path(temp_dir)

            img_path = temp_dir_path / "input.jpg"
            if isinstance(image, bytes):
                img_path.write_bytes(image)
            elif isinstance(image, Path):
                shutil.copy(image, img_path)
            elif isinstance(image, Image.Image):
                image.convert("RGB").save(img_path, format="JPEG")
            else:
                raise ValueError("Unsupported image type")

            out_dir = temp_dir_path / "output"
            out_dir.mkdir(parents=True, exist_ok=True)

            # Try modern mineru CLI first shape, then magic-pdf legacy flags.
            # Annotate as list[str] so mypy accepts subprocess.run(args=...).
            cmd: list[str]
            env: dict[str, str] | None
            if self._cli_name == "mineru":
                cmd = [
                    self._cli,
                    "-p",
                    str(img_path),
                    "-o",
                    str(out_dir),
                    "-b",
                    "pipeline",
                    "-m",
                    "ocr",
                ]
                env = None
            else:
                config_path = temp_dir_path / "magic-pdf.json"
                config_path.write_text(
                    json.dumps({"table_config": {"model": "tablemaster", "enable": True}}),
                    encoding="utf-8",
                )
                cmd = [self._cli, "-p", str(img_path), "-o", str(out_dir), "-m", "ocr"]
                env = {"MAGIC_PDF_CONFIG": str(config_path)}

            try:
                subprocess.run(
                    cmd,
                    check=True,
                    capture_output=True,
                    text=True,
                    env=env,
                    timeout=300,
                )
            except subprocess.TimeoutExpired as e:
                raise RuntimeError("MinerU timed out after 300s") from e
            except subprocess.CalledProcessError as e:
                # Fallback: try alternate flag set if modern CLI rejected options
                if self._cli_name == "mineru":
                    cmd2: list[str] = [self._cli, "-p", str(img_path), "-o", str(out_dir)]
                    try:
                        subprocess.run(cmd2, check=True, capture_output=True, text=True, timeout=300)
                    except subprocess.CalledProcessError as e2:
                        raise RuntimeError(f"MinerU failed: {e2.stderr or e.stderr}") from e2
                else:
                    raise RuntimeError(f"MinerU failed: {e.stderr}") from e

            md_files = list(out_dir.rglob("*.md"))
            if not md_files:
                logger.debug("MinerU produced no markdown under %s", out_dir)
                return ""

            # Prefer longest non-empty md (main content)
            md_files.sort(key=lambda p: p.stat().st_size, reverse=True)
            return md_files[0].read_text(encoding="utf-8")

    def unload(self) -> None:
        pass

"""CLI entry point for finreportparser.

Commands:
  parse INPUT  — parse a single PDF to markdown + JSON
  batch DIR    — parse all PDFs in a directory (ProcessPool when workers > 1)
  doctor       — check environment, dependencies, and effective config
"""

import importlib
import importlib.util
import logging
import shutil
import sys
from pathlib import Path

import typer

logger = logging.getLogger(__name__)

app = typer.Typer(
    name="finreportparser",
    help="Local Chinese financial report PDF parser",
    no_args_is_help=True,
)


@app.command()
def parse(
    input_pdf: str = typer.Argument(..., help="Path to the PDF file to parse."),
    profile: str | None = typer.Option(
        "auto",
        "--profile",
        help="Preset: auto | lite | balanced | quality | cloud (aliases: fast, max-quality, hq, mistral).",
    ),
    mode: str | None = typer.Option(
        None,
        "--mode",
        help="Quality mode: fast | balanced | max-quality (overrides profile mode).",
    ),
    out: str | None = typer.Option(
        None,
        "--out",
        help="Output directory (default: ./output or config out_dir).",
    ),
    sidecar: bool | None = typer.Option(
        None,
        "--sidecar/--no-sidecar",
        help="Write sidecar .md next to the PDF.",
    ),
    resume: bool | None = typer.Option(
        None,
        "--resume/--no-resume",
        help="Resume from cache if available.",
    ),
    workers: int | None = typer.Option(
        None,
        "--workers",
        help="Number of worker processes (default: config value).",
    ),
    ocr_backend: str | None = typer.Option(
        None,
        "--ocr-backend",
        help="OCR backend: paddle | mistral | pix2text | unlimited-ocr | smolvlm",
    ),
    document_backend: str | None = typer.Option(
        None,
        "--document-backend",
        help="Full-document backend: native | mineru | mistral (mistral = cloud OCR of the whole PDF)",
    ),
    table_backend: str | None = typer.Option(
        None,
        "--table-backend",
        help="Table extraction backend: paddle | mineru",
    ),
    vlm_backend: str | None = typer.Option(
        None,
        "--vlm-backend",
        help="VLM backend: none | paddle_vl | smolvlm | edge | llamacpp_http "
        "(edge = SmolVLM-256M classify + OCR fusion)",
    ),
    formula_backend: str | None = typer.Option(
        None,
        "--formula-backend",
        help="none|l1|pix2text|auto",
    ),
    image_max_edge: int | None = typer.Option(
        None,
        "--image-max-edge",
        help="Maximum edge length for rendered page images (512–2048).",
    ),
    strip_headers_footers: bool | None = typer.Option(
        None,
        "--strip-headers-footers/--no-strip-headers-footers",
        help=(
            "Drop detected page headers/footers (geometry, patterns, cross-page "
            "repeats) and residual lines in markdown. Default: config "
            "(usually true). Use --no-strip-headers-footers to keep them."
        ),
    ),
    parse_method: str | None = typer.Option(
        None,
        "--parse-method",
        help="MinerU-style method: auto | txt | ocr (default: config auto).",
    ),
    reading_order: str | None = typer.Option(
        None,
        "--reading-order",
        help="Block order: simple | columns (Marker/MinerU multi-col; default columns).",
    ),
) -> None:
    """Parse a single PDF file into markdown and JSON."""
    from finreportparser.config import load_config
    from finreportparser.extract.pdf_text import CorruptPdfError, EncryptedPdfError
    from finreportparser.pipeline.orchestrator import parse_pdf_to_files

    pdf_path = Path(input_pdf)
    if not pdf_path.is_file():
        typer.echo(f"Error: file not found: {pdf_path}", err=True)
        raise typer.Exit(code=1)

    overrides: dict = {}
    if profile is not None:
        overrides["profile"] = profile
    elif mode is None:
        overrides["profile"] = "balanced"
    if mode is not None:
        overrides["mode"] = mode
    if out is not None:
        overrides["out_dir"] = out
    if sidecar is not None:
        overrides["sidecar"] = sidecar
    if resume is not None:
        overrides["resume"] = resume
    if workers is not None:
        overrides["workers"] = workers
    if ocr_backend is not None:
        overrides["ocr_backend"] = ocr_backend
        if ocr_backend == "mistral":
            overrides["allow_ocr"] = True
    if document_backend is not None:
        overrides["document_backend"] = document_backend
    if table_backend is not None:
        overrides["table_backend"] = table_backend
    if vlm_backend is not None:
        overrides["vlm_backend"] = vlm_backend
        overrides["allow_vlm"] = vlm_backend != "none"
    if formula_backend is not None:
        overrides["formula_backend"] = formula_backend
    if image_max_edge is not None:
        overrides["image_max_edge"] = image_max_edge
    if strip_headers_footers is not None:
        overrides["strip_headers_footers"] = strip_headers_footers
    if parse_method is not None:
        overrides["parse_method"] = parse_method
    if reading_order is not None:
        overrides["reading_order"] = reading_order

    try:
        config = load_config(overrides=overrides)
    except Exception as e:
        typer.echo(f"Error: invalid configuration: {e}", err=True)
        raise typer.Exit(code=1) from None

    try:
        md_path, json_path = parse_pdf_to_files(
            pdf_path,
            config,
            out_dir=out,
            resume=config.resume,
        )
    except EncryptedPdfError as e:
        typer.echo(f"Error: encrypted PDF — {e}", err=True)
        raise typer.Exit(code=1) from None
    except CorruptPdfError as e:
        typer.echo(f"Error: corrupt or unreadable PDF — {e}", err=True)
        raise typer.Exit(code=1) from None
    except Exception as e:
        import traceback

        traceback.print_exc()
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(code=1) from None

    typer.echo(f"markdown: {md_path}")
    typer.echo(f"json:     {json_path}")
    _echo_quality_summary(json_path)
    raise typer.Exit(code=0)


@app.command()
def batch(
    directory: str = typer.Argument(..., help="Directory containing PDF files."),
    mode: str | None = typer.Option(None, "--mode", help="Quality mode (overrides profile mode)."),
    profile: str | None = typer.Option(None, "--profile", help="Preset: auto | lite | balanced | quality | cloud."),
    workers: int | None = typer.Option(None, "--workers", help="Number of worker processes (default: config value)."),
    out: str | None = typer.Option(None, "--out", help="Output directory."),
    resume: bool | None = typer.Option(None, "--resume/--no-resume", help="Resume from cache (default: config value)."),
    strip_headers_footers: bool | None = typer.Option(
        None,
        "--strip-headers-footers/--no-strip-headers-footers",
        help=(
            "Drop detected page headers/footers. Default: config (usually true). "
            "Use --no-strip-headers-footers to keep them."
        ),
    ),
) -> None:
    """Parse all PDFs in a directory."""
    dir_path = Path(directory)
    if not dir_path.is_dir():
        typer.echo(f"Error: directory not found: {dir_path}", err=True)
        raise typer.Exit(code=1)

    from finreportparser.batch.runner import run_batch
    from finreportparser.config import load_config

    overrides: dict = {}
    if mode is not None:
        overrides["mode"] = mode
    if profile is not None:
        overrides["profile"] = profile
    if workers is not None:
        overrides["workers"] = workers
    if resume is not None:
        overrides["resume"] = resume
    if out is not None:
        overrides["out_dir"] = out
    if strip_headers_footers is not None:
        overrides["strip_headers_footers"] = strip_headers_footers

    try:
        config = load_config(overrides=overrides)
    except Exception as e:
        typer.echo(f"Error: invalid configuration: {e}", err=True)
        raise typer.Exit(code=1) from None

    try:
        success, failed = run_batch(dir_path, config, out_dir=out, resume=config.resume)
    except Exception as e:
        typer.echo(f"Error: batch processing failed: {e}", err=True)
        raise typer.Exit(code=1) from None

    typer.echo(f"\nDone: {success} ok, {failed} failed")
    raise typer.Exit(code=0 if failed == 0 else 1)


def _echo_quality_summary(json_path: str | Path) -> None:
    """Print a one-line quality summary from parse JSON if present."""
    try:
        import json
        from pathlib import Path as _Path

        data = json.loads(_Path(json_path).read_text(encoding="utf-8"))
        pages = data.get("pages") or []
        n_pages = len(pages)
        n_tables = 0
        n_charts = 0
        n_metrics = len(data.get("metrics") or [])
        for page in pages:
            for block in page.get("blocks") or []:
                btype = block.get("type")
                if btype == "table":
                    n_tables += 1
                elif btype == "chart":
                    n_charts += 1
        quality = data.get("quality") or {}
        extra = ""
        if quality:
            extra = f"  quality_keys={list(quality)[:6]}"
        typer.echo(f"summary: pages={n_pages} tables={n_tables} charts={n_charts} metrics={n_metrics}{extra}")
    except Exception as e:
        logger.debug("quality summary skipped: %s", e)


def _echo_effective_config() -> None:
    """Print resolved default config (profile-aware mode flags)."""
    try:
        from finreportparser.config import load_config

        cfg = load_config(overrides={"profile": "balanced"})
        typer.echo("---- effective config (profile=balanced) ----")
        typer.echo(f"  mode={cfg.mode} workers={cfg.workers}")
        typer.echo(
            f"  ocr={cfg.ocr_backend} table={cfg.table_backend} vlm={cfg.vlm_backend} formula={cfg.formula_backend}"
        )
        typer.echo(
            f"  allow_ocr={cfg.allow_ocr} allow_structure={cfg.allow_structure} "
            f"allow_vlm={cfg.allow_vlm} prefer_text_tables={cfg.prefer_text_tables}"
        )
        typer.echo(
            f"  structure_only_if_text_weak={cfg.structure_only_if_text_weak} "
            f"strip_headers_footers={cfg.strip_headers_footers}"
        )
        typer.echo(f"  out_dir={cfg.out_dir} model_dir={cfg.model_dir}")
    except Exception as e:
        typer.echo(f"WARN  effective config: unable to load ({e})")


@app.command()
def doctor() -> None:
    """Check environment, dependencies, and configuration."""
    from finreportparser import __version__

    issues = 0
    warnings = 0

    typer.echo(f"OK    finreportparser: {__version__}")
    py_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    typer.echo(f"OK    python: {py_version}")

    if importlib.util.find_spec("fitz"):
        typer.echo("OK    pymupdf: available")
    else:
        typer.echo("FAIL  pymupdf: MISSING (required)")
        issues += 1

    if importlib.util.find_spec("paddleocr"):
        typer.echo("OK    paddleocr: available")
    else:
        typer.echo("WARN  paddleocr: not installed (OCR will be skipped)")
        warnings += 1

    from finreportparser.ocr.mistral_ocr import mistral_api_key

    if mistral_api_key():
        typer.echo("OK    mistral: MISTRAL_API_KEY is set (cloud OCR)")
    else:
        typer.echo("WARN  mistral: MISTRAL_API_KEY unset (skip --profile cloud)")

    if importlib.util.find_spec("paddle"):
        typer.echo("OK    paddlepaddle: available")
    else:
        typer.echo(
            "WARN  paddlepaddle: not installed "
            "(uv pip install paddlepaddle==3.2.0 -i https://www.paddlepaddle.org.cn/packages/stable/cpu/)"
        )
        warnings += 1

    if importlib.util.find_spec("transformers"):
        typer.echo("OK    transformers: available")
    else:
        typer.echo("WARN  transformers: not installed (edge/SmolVLM unavailable; uv sync --extra vlm)")
        warnings += 1

    llama_server = shutil.which("llama-server")
    if llama_server:
        typer.echo(f"OK    llama-server: {llama_server}")
    else:
        typer.echo("WARN  llama-server: not on PATH (llamacpp_http sidecar optional)")
        warnings += 1

    ram_gb: float | None = None
    try:
        import psutil

        mem = psutil.virtual_memory()
        ram_gb = mem.available / (1024**3)
    except ImportError:
        try:
            meminfo_text = Path("/proc/meminfo").read_text()
            for line in meminfo_text.splitlines():
                if line.startswith("MemAvailable:"):
                    kb = int(line.split()[1])
                    ram_gb = kb / (1024**2)
                    break
        except (OSError, ValueError) as e:
            logger.debug("Could not read /proc/meminfo: %s", e)

    if ram_gb is not None:
        if ram_gb < 8.0:
            typer.echo(f"WARN  free RAM: {ram_gb:.1f} GB (< 8 GB recommended)")
            warnings += 1
        else:
            typer.echo(f"OK    free RAM: {ram_gb:.1f} GB")
    else:
        typer.echo("WARN  free RAM: unable to determine")
        warnings += 1

    try:
        from finreportparser.config import load_config

        config = load_config()
        model_dir = Path(config.model_dir)
        if model_dir.exists():
            typer.echo(f"OK    model_dir: {model_dir}")
        else:
            typer.echo(f"WARN  model_dir: {model_dir} (does not exist yet)")
            warnings += 1
    except Exception as e:
        typer.echo(f"WARN  model_dir: unable to check ({e})")
        warnings += 1

    if importlib.util.find_spec("openvino"):
        typer.echo("OK    openvino: available")
    else:
        typer.echo("INFO  openvino: not installed (optional, for accelerated inference)")

    if importlib.util.find_spec("onnxruntime"):
        typer.echo("OK    onnxruntime: available")
    else:
        typer.echo("INFO  onnxruntime: not installed (optional fallback)")

    try:
        config = load_config()
        if config.enable_hpi:
            typer.echo("INFO  HPI: enabled in config (will attempt to use OpenVINO/ONNX)")
        else:
            typer.echo("INFO  HPI: disabled in config")
    except Exception as e:
        logger.debug("Could not check HPI config: %s", e)

    if importlib.util.find_spec("pix2text"):
        typer.echo("OK    pix2text: available")
    else:
        typer.echo("WARN  pix2text: not installed (formula extraction will fallback to L1; uv sync --extra formula)")
        warnings += 1

    typer.echo("INFO  unlimited-ocr backend: experimental (requires transformers+torch; may be incomplete)")

    typer.echo("")
    _echo_effective_config()
    typer.echo("")
    if issues > 0:
        typer.echo(f"FAIL  {issues} issue(s), {warnings} warning(s)")
        raise typer.Exit(code=1)
    else:
        typer.echo(f"OK    0 issues, {warnings} warning(s)")
        raise typer.Exit(code=0)


def main() -> None:
    app()


if __name__ == "__main__":
    app()

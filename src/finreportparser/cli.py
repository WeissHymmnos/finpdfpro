"""CLI entry point for finreportparser.

Commands:
  parse INPUT  — parse a single PDF to markdown + JSON
  batch DIR    — parse all PDFs in a directory (sequential, T28 will add multiprocessing)
  doctor       — check environment and dependencies
"""

import importlib
import importlib.util
import sys
from pathlib import Path
from typing import Optional

import typer

app = typer.Typer(
    name="finreportparser",
    help="Local Chinese financial report PDF parser",
    no_args_is_help=True,
)


@app.command()
def parse(
    input_pdf: str = typer.Argument(..., help="Path to the PDF file to parse."),
    mode: str = typer.Option(
        "balanced",
        "--mode",
        help="Quality mode: fast | balanced | max-quality",
    ),
    out: Optional[str] = typer.Option(
        None,
        "--out",
        help="Output directory (default: ./output or config out_dir).",
    ),
    sidecar: bool = typer.Option(
        False,
        "--sidecar/--no-sidecar",
        help="Write sidecar .md next to the PDF.",
    ),
    resume: bool = typer.Option(
        True,
        "--resume/--no-resume",
        help="Resume from cache if available.",
    ),
    workers: Optional[int] = typer.Option(
        None,
        "--workers",
        help="Number of worker processes (default: config value).",
    ),
    table_backend: Optional[str] = typer.Option(
        None,
        "--table-backend",
        help="Table extraction backend: paddle | mineru",
    ),
    vlm_backend: Optional[str] = typer.Option(
        None,
        "--vlm-backend",
        help="VLM backend: none | paddle_vl | smolvlm | llamacpp_http",
    ),
    image_max_edge: Optional[int] = typer.Option(
        None,
        "--image-max-edge",
        help="Maximum edge length for rendered page images (512–768).",
    ),
) -> None:
    """Parse a single PDF file into markdown and JSON."""
    from finreportparser.config import load_config
    from finreportparser.pipeline.orchestrator import parse_pdf_to_files
    from finreportparser.extract.pdf_text import EncryptedPdfError, CorruptPdfError

    pdf_path = Path(input_pdf)
    if not pdf_path.is_file():
        typer.echo(f"Error: file not found: {pdf_path}", err=True)
        raise typer.Exit(code=1)

    overrides: dict = {"mode": mode}
    if out is not None:
        overrides["out_dir"] = out
    if sidecar:
        overrides["sidecar"] = True
    overrides["resume"] = resume
    if workers is not None:
        overrides["workers"] = workers
    if table_backend is not None:
        overrides["table_backend"] = table_backend
    if vlm_backend is not None:
        overrides["vlm_backend"] = vlm_backend
    if image_max_edge is not None:
        overrides["image_max_edge"] = image_max_edge

    try:
        config = load_config(overrides=overrides)
    except FileNotFoundError as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(code=1)
    except Exception as e:
        typer.echo(f"Error: invalid configuration: {e}", err=True)
        raise typer.Exit(code=1)

    try:
        md_path, json_path = parse_pdf_to_files(
            pdf_path,
            config,
            out_dir=out,
            resume=resume,
        )
    except EncryptedPdfError as e:
        typer.echo(f"Error: encrypted PDF — {e}", err=True)
        raise typer.Exit(code=1)
    except CorruptPdfError as e:
        typer.echo(f"Error: corrupt or unreadable PDF — {e}", err=True)
        raise typer.Exit(code=1)
    except Exception as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(code=1)

    typer.echo(f"markdown: {md_path}")
    typer.echo(f"json:     {json_path}")
    raise typer.Exit(code=0)


@app.command()
def batch(
    directory: str = typer.Argument(..., help="Directory containing PDF files."),
    mode: str = typer.Option("balanced", "--mode", help="Quality mode."),
    out: Optional[str] = typer.Option(None, "--out", help="Output directory."),
    resume: bool = typer.Option(True, "--resume/--no-resume", help="Resume from cache."),
) -> None:
    """Parse all PDFs in a directory (sequential loop)."""
    dir_path = Path(directory)
    if not dir_path.is_dir():
        typer.echo(f"Error: directory not found: {dir_path}", err=True)
        raise typer.Exit(code=1)

    pdf_files = sorted(dir_path.glob("*.pdf"))
    if not pdf_files:
        typer.echo(f"No PDF files found in {dir_path}", err=True)
        raise typer.Exit(code=1)

    typer.echo(f"Found {len(pdf_files)} PDF(s) in {dir_path}")

    from finreportparser.config import load_config
    from finreportparser.pipeline.orchestrator import parse_pdf_to_files
    from finreportparser.extract.pdf_text import EncryptedPdfError, CorruptPdfError

    overrides: dict = {"mode": mode, "resume": resume}
    if out is not None:
        overrides["out_dir"] = out

    try:
        config = load_config(overrides=overrides)
    except Exception as e:
        typer.echo(f"Error: invalid configuration: {e}", err=True)
        raise typer.Exit(code=1)

    success = 0
    failed = 0
    for pdf in pdf_files:
        typer.echo(f"\n--- {pdf.name} ---")
        try:
            md_path, json_path = parse_pdf_to_files(
                pdf, config, out_dir=out, resume=resume
            )
            typer.echo(f"  markdown: {md_path}")
            typer.echo(f"  json:     {json_path}")
            success += 1
        except (EncryptedPdfError, CorruptPdfError) as e:
            typer.echo(f"  SKIP: {e}", err=True)
            failed += 1
        except Exception as e:
            typer.echo(f"  FAIL: {e}", err=True)
            failed += 1

    typer.echo(f"\nDone: {success} ok, {failed} failed")
    raise typer.Exit(code=0 if failed == 0 else 1)


@app.command()
def doctor() -> None:
    """Check environment, dependencies, and configuration."""
    issues = 0
    warnings = 0

    py_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if sys.version_info < (3, 11):
        typer.echo(f"FAIL  python: {py_version} (requires >=3.11)")
        issues += 1
    else:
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

    ram_gb: Optional[float] = None
    try:
        import psutil
        mem = psutil.virtual_memory()
        ram_gb = mem.available / (1024 ** 3)
    except ImportError:
        try:
            meminfo_text = Path("/proc/meminfo").read_text()
            for line in meminfo_text.splitlines():
                if line.startswith("MemAvailable:"):
                    kb = int(line.split()[1])
                    ram_gb = kb / (1024 ** 2)
                    break
        except Exception:
            pass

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
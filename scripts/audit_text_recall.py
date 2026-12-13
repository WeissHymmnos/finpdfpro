#!/usr/bin/env python3
"""Audit text-layer token recall of the shipped parse pipeline.

For each PDF, compare tokens extracted directly from PyMuPDF with the tokens
present in the rendered Markdown. This catches content loss from routing,
table filters, header/footer stripping, and deduplication without requiring an
external benchmark corpus.

Usage:
  uv run python scripts/audit_text_recall.py tests/fixtures tests/fixtures/broker
  uv run python scripts/audit_text_recall.py ~/reports --profile lite --limit 20
  uv run python scripts/audit_text_recall.py ~/reports --min-recall 0.95 --out audit.json
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import tempfile
from pathlib import Path

import pymupdf as fitz

from finreportparser.config import load_config
from finreportparser.output.markdown import render_markdown
from finreportparser.pipeline.orchestrator import parse_pdf

# CJK runs of >=2 chars + alphanumeric tokens of >=2 chars. The negative
# lookbehind prevents counting 14.6% inside 114.6% as a separate token.
_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]{2,}|(?<![A-Za-z0-9])[A-Za-z0-9][A-Za-z0-9._%\-]{1,}")


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def text_tokens(text: str) -> set[str]:
    """Return content tokens used by the recall audit.

    Join words broken by a hard hyphen + newline first. A parser that correctly
    reflows ``Boller-\nslev`` to ``Bollerslev`` must not be penalized against
    the raw text layer's two fragments.
    """
    text = re.sub(r"([A-Za-z])-\s*\n\s*([A-Za-z])", r"\1\2", text or "")
    return {token for token in _TOKEN_RE.findall(text) if len(token) >= 2}


def audit_pdf(
    pdf_path: Path,
    *,
    profile: str = "lite",
    strip_headers_footers: bool = True,
    out_dir: Path | None = None,
) -> dict:
    """Parse one PDF and return recall statistics against its text layer."""
    work_dir = out_dir or Path(tempfile.mkdtemp(prefix="frp-audit-"))
    config = load_config(
        overrides={
            "profile": profile,
            "out_dir": str(work_dir),
            "cache_dir": str(work_dir / f".cache_{pdf_path.stem}"),
            "resume": False,
        }
    )
    try:
        document = parse_pdf(pdf_path, config, out_dir=work_dir, resume=False)
        markdown = render_markdown(
            document,
            strip_headers_footers=strip_headers_footers,
        )
    except Exception as exc:  # noqa: BLE001 - report every parse failure
        return {
            "pdf": str(pdf_path),
            "name": pdf_path.name,
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
        }

    with fitz.open(str(pdf_path)) as doc:
        raw_text = "".join(page.get_text() for page in doc)
        page_count = doc.page_count

    expected = text_tokens(raw_text)
    rendered = _norm(markdown)
    missing = sorted(token for token in expected if _norm(token) not in rendered)
    recall = 1.0 - len(missing) / max(1, len(expected))
    return {
        "pdf": str(pdf_path),
        "name": pdf_path.name,
        "ok": True,
        "pages": page_count,
        "tokens": len(expected),
        "missing": len(missing),
        "recall": round(recall, 6),
        "missing_sample": missing[:10],
        "chars": len(markdown),
    }


def collect_pdfs(paths: list[str]) -> list[Path]:
    """Expand files/directories, skipping hidden files and empty PDFs."""
    found: list[Path] = []
    for raw in paths:
        path = Path(raw).expanduser()
        candidates = [path] if path.is_file() else sorted(path.rglob("*.pdf"))
        for candidate in candidates:
            if candidate.suffix.lower() != ".pdf":
                continue
            if candidate.name.startswith("."):
                continue
            try:
                if candidate.stat().st_size == 0:
                    continue
            except OSError:
                continue
            found.append(candidate)
    # Stable de-duplication
    seen: set[Path] = set()
    unique: list[Path] = []
    for path in found:
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(path)
    return unique


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", help="PDF files or directories")
    parser.add_argument("--profile", default="lite", choices=["lite", "balanced", "quality"])
    parser.add_argument("--limit", type=int, default=0, help="Audit at most N PDFs (0 = all)")
    parser.add_argument("--min-recall", type=float, default=None, help="Exit 1 below this recall")
    parser.add_argument("--keep-headers", action="store_true", help="Do not strip headers/footers")
    parser.add_argument("--out", help="Write per-file JSON results here")
    args = parser.parse_args(argv)

    pdfs = collect_pdfs(args.paths)
    if args.limit > 0:
        pdfs = pdfs[: args.limit]
    if not pdfs:
        print("No PDFs found", file=sys.stderr)
        return 2

    results: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="frp-recall-") as tmp:
        for index, pdf in enumerate(pdfs, 1):
            result = audit_pdf(
                pdf,
                profile=args.profile,
                strip_headers_footers=not args.keep_headers,
                out_dir=Path(tmp) / f"doc-{index}",
            )
            results.append(result)
            if not result["ok"]:
                print(f"ERR   {result['name']}: {result['error']}")
                continue
            print(f"{result['recall']:.3f}  pages={result['pages']:3}  missing={result['missing']:4}  {result['name']}")
            if result["missing_sample"]:
                print(f"       sample: {result['missing_sample']}")

    good = [r for r in results if r["ok"]]
    recalls = [float(r["recall"]) for r in good]
    summary = {
        "total": len(results),
        "ok": len(good),
        "crashes": len(results) - len(good),
        "min_recall": round(min(recalls), 6) if recalls else None,
        "median_recall": round(statistics.median(recalls), 6) if recalls else None,
        "mean_recall": round(statistics.mean(recalls), 6) if recalls else None,
        "profile": args.profile,
        "strip_headers_footers": not args.keep_headers,
        "results": results,
    }
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(f"wrote {args.out}")

    if summary["crashes"]:
        return 1
    if args.min_recall is not None and recalls and min(recalls) < args.min_recall:
        print(
            f"FAIL: min recall {min(recalls):.3f} < {args.min_recall:.3f}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

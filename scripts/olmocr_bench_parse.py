#!/usr/bin/env python3
"""Parse olmOCR-Bench PDFs via shipped FinReportParser entry points.

Writes markdown named for the official scorer::

    <out>/<candidate>/<pdf_rel_stem>_pg{page}_repeat1.md

Uses ``load_config`` + ``parse_pdf`` + ``render_markdown`` (real product path).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _md_name(pdf_rel: str, page: int, repeat: int = 1) -> str:
    # Flatten category/subdir so scorer can match with flat or nested names
    stem = Path(pdf_rel).with_suffix("").as_posix().replace("/", "__")
    return f"{stem}_pg{page}_repeat{repeat}.md"


def parse_one(
    pdf_path: Path,
    *,
    profile: str,
    out_dir: Path,
    pdf_rel: str,
    strip_headers_footers: bool,
    parse_method: str,
    reading_order: str,
    document_backend: str = "native",
) -> dict:
    sys.path.insert(0, str(REPO / "src"))
    from finreportparser.config import load_config
    from finreportparser.output.markdown import render_markdown
    from finreportparser.pipeline.orchestrator import parse_pdf

    odir = out_dir / ".cache" / pdf_path.stem
    odir.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    row: dict = {"pdf": pdf_rel, "ok": False, "error": "", "pages": 0, "elapsed_s": None}
    try:
        cfg = load_config(
            overrides={
                "profile": profile,
                "resume": False,
                "out_dir": str(odir),
                "cache_dir": str(odir / ".cache"),
                "strip_headers_footers": strip_headers_footers,
                "parse_method": parse_method,
                "reading_order": reading_order,
                "emit_content_list": False,
                "append_text_layer": document_backend == "native",
                "document_backend": document_backend,
                "mineru_merge_text_layer": True,
            }
        )
        doc = parse_pdf(pdf_path, cfg, out_dir=odir, resume=False)
        # Full text-layer dump for presence unit tests (native path)
        text_dump = None
        if document_backend == "native":
            try:
                import pymupdf as fitz

                with fitz.open(pdf_path) as fdoc:
                    text_dump = "\n".join(p.get_text("text") or "" for p in fdoc)
            except Exception:
                text_dump = None
        if document_backend == "mineru":
            # MinerU path already embedded processed markdown in TEXT/TABLE blocks
            parts = []
            for page in doc.pages:
                for b in page.blocks:
                    if b.text:
                        parts.append(b.text)
            md = "\n\n".join(parts).strip() + "\n"
        else:
            md = render_markdown(
                doc,
                strip_headers_footers=strip_headers_footers,
                append_text_layer=True,
                text_layer_dump=text_dump,
            )

        # strip YAML frontmatter for cleaner presence matching (optional keep)
        # Bench presence tests use fuzzy match; frontmatter rarely hurts but can
        # inject title noise. Keep body only if frontmatter present.
        body = md
        if body.startswith("---"):
            parts = body.split("---", 2)
            if len(parts) >= 3:
                body = parts[2].lstrip("\n")
        # Also emit per-page md files for scorer (bench is single-page PDFs usually)
        n_pages = max(1, len(doc.pages))
        for page in doc.pages:
            page_parts = []
            for b in page.blocks:
                if b.text:
                    page_parts.append(b.text)
            page_md = "\n\n".join(page_parts).strip() + "\n"
            # Prefer full-doc body for single-page PDFs (matches how tools emit)
            if n_pages == 1:
                page_md = body if body.strip() else page_md
            name = _md_name(pdf_rel, page.page_num, 1)
            (out_dir / name).write_text(page_md, encoding="utf-8")
        # full doc dump for debugging
        (out_dir / (_md_name(pdf_rel, 1, 1).replace("_pg1_", "_full_"))).write_text(body, encoding="utf-8")
        row.update(
            {
                "ok": True,
                "pages": n_pages,
                "chars": len(body),
                "elapsed_s": round(time.monotonic() - t0, 3),
            }
        )
    except Exception as e:
        row["error"] = f"{type(e).__name__}: {e}"
        row["traceback"] = traceback.format_exc()[-1200:]
        row["elapsed_s"] = round(time.monotonic() - t0, 3)
        # write empty md so scorer can still run
        name = _md_name(pdf_rel, 1, 1)
        (out_dir / name).write_text("", encoding="utf-8")
    return row


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Parse olmOCR-Bench PDFs with FinReportParser")
    p.add_argument("--pdfs-root", required=True, help="Root containing pdfs/ or category folders")
    p.add_argument("--pdf-list", default="", help="File with relative pdf paths (one per line)")
    p.add_argument("--out", required=True, help="Candidate output directory")
    p.add_argument("--profile", default="balanced")
    p.add_argument("--parse-method", default="auto")
    p.add_argument("--reading-order", default="columns")
    p.add_argument(
        "--document-backend",
        default="native",
        choices=["native", "mineru"],
        help="native pipeline or real MinerU CLI (document_backend=mineru)",
    )
    p.add_argument("--strip-headers-footers", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--limit", type=int, default=0)
    args = p.parse_args(argv)

    pdfs_root = Path(args.pdfs_root)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    rels: list[str] = []
    if args.pdf_list:
        rels = [l.strip() for l in Path(args.pdf_list).read_text().splitlines() if l.strip()]
    else:
        for pdf in sorted(pdfs_root.rglob("*.pdf")):
            try:
                rels.append(str(pdf.relative_to(pdfs_root)))
            except ValueError:
                rels.append(pdf.name)

    if args.limit and args.limit > 0:
        rels = rels[: args.limit]

    rows = []
    for i, rel in enumerate(rels, 1):
        # accept pdfs_root/pdfs/rel or pdfs_root/rel
        candidates = [pdfs_root / rel, pdfs_root / "pdfs" / rel, pdfs_root / "bench_data" / "pdfs" / rel]
        path = next((c for c in candidates if c.is_file()), None)
        if path is None:
            print(f"MISSING {rel}", flush=True)
            rows.append({"pdf": rel, "ok": False, "error": "missing_file"})
            continue
        print(f"[{i}/{len(rels)}] parse {rel}", flush=True)
        row = parse_one(
            path,
            profile=args.profile,
            out_dir=out,
            pdf_rel=rel,
            strip_headers_footers=args.strip_headers_footers,
            parse_method=args.parse_method,
            reading_order=args.reading_order,
            document_backend=args.document_backend,
        )
        rows.append(row)
        flag = "OK" if row.get("ok") else "FAIL"
        print(f"  {flag} pages={row.get('pages')} chars={row.get('chars')} {row.get('error', '')}", flush=True)

    (out / "parse_manifest.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    ok = sum(1 for r in rows if r.get("ok"))
    print(f"Done {ok}/{len(rows)} ok → {out}")
    return 0 if ok == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Generate Marker / MinerU / plain-pymupdf markdown for olmOCR-Bench scoring.

Each backend writes the same filename layout as ``olmocr_bench_parse.py``.
Falls back gracefully when Marker/MinerU CLI is not installed (records error).
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path


def _md_name(pdf_rel: str, page: int = 1, repeat: int = 1) -> str:
    stem = Path(pdf_rel).with_suffix("").as_posix().replace("/", "__")
    return f"{stem}_pg{page}_repeat{repeat}.md"


def resolve_pdf(pdfs_root: Path, rel: str) -> Path | None:
    for c in (pdfs_root / rel, pdfs_root / "pdfs" / rel, pdfs_root / "bench_data" / "pdfs" / rel):
        if c.is_file():
            return c
    return None


def parse_pymupdf(pdf: Path) -> str:
    import pymupdf as fitz

    doc = fitz.open(pdf)
    parts = []
    for page in doc:
        parts.append(page.get_text("text"))
    doc.close()
    return "\n".join(parts).strip() + "\n"


def parse_marker(pdf: Path) -> str:
    """Call marker_single CLI (marker-pdf package) if available."""
    cli = shutil.which("marker_single")
    if not cli:
        # venv-relative
        cand = Path(sys.executable).parent / "marker_single"
        cli = str(cand) if cand.is_file() else None
    if not cli:
        raise RuntimeError("marker_single not installed (pip install marker-pdf)")
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        cmd = [
            cli,
            str(pdf),
            "--output_dir",
            str(out),
            "--mode",
            "fast",  # CPU-friendly
            "--disable_image_extraction",
            "--output_format",
            "markdown",
        ]
        env = dict(**{k: v for k, v in __import__("os").environ.items()})
        # Ensure surya can find llama-server when brew-installed
        if shutil.which("llama-server"):
            env.setdefault("LLAMA_CPP_BINARY", shutil.which("llama-server"))
            env["PATH"] = str(Path(shutil.which("llama-server")).parent) + ":" + env.get("PATH", "")
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=900, env=env)
        if r.returncode != 0:
            raise RuntimeError(f"marker failed rc={r.returncode}: {(r.stderr or r.stdout)[-800:]}")
        mds = list(out.rglob("*.md"))
        if not mds:
            raise RuntimeError(f"marker produced no markdown; stdout={(r.stdout or '')[-400:]}")
        mds.sort(key=lambda p: p.stat().st_size, reverse=True)
        return mds[0].read_text(encoding="utf-8", errors="replace")


def parse_mineru(pdf: Path) -> str:
    """Real MinerU CLI (mineru package). Prefer pipeline backend for CPU.

    Raises if mineru/magic-pdf is not installed — no silent paddle fallback.
    """
    cli = shutil.which("mineru") or shutil.which("magic-pdf")
    if not cli:
        # venv-local
        cand = Path(sys.executable).parent / "mineru"
        cli = str(cand) if cand.is_file() else None
    if not cli:
        raise RuntimeError("mineru CLI not installed (pip install mineru)")
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        if Path(cli).name == "mineru":
            # pipeline = official CPU-compatible path (not VLM hybrid)
            cmd = [
                cli,
                "-p",
                str(pdf),
                "-o",
                str(out),
                "-b",
                "pipeline",
                "-m",
                "auto",
            ]
        else:
            cmd = [cli, "-p", str(pdf), "-o", str(out), "-m", "auto"]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
        if r.returncode != 0:
            raise RuntimeError(f"mineru failed rc={r.returncode}: {(r.stderr or r.stdout or '')[-800:]}")
        mds = list(out.rglob("*.md"))
        if not mds:
            raise RuntimeError(f"mineru produced no markdown; stdout={(r.stdout or '')[-400:]}")
        mds.sort(key=lambda p: p.stat().st_size, reverse=True)
        return mds[0].read_text(encoding="utf-8", errors="replace")


BACKENDS = {
    "pymupdf": parse_pymupdf,
    "marker": parse_marker,
    "mineru": parse_mineru,
}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--pdfs-root", required=True)
    p.add_argument("--pdf-list", required=True)
    p.add_argument("--out-root", required=True, help="Parent of candidate folders")
    p.add_argument("--backends", default="pymupdf,marker,mineru")
    p.add_argument("--limit", type=int, default=0)
    args = p.parse_args(argv)

    pdfs_root = Path(args.pdfs_root)
    out_root = Path(args.out_root)
    rels = [l.strip() for l in Path(args.pdf_list).read_text().splitlines() if l.strip()]
    if args.limit:
        rels = rels[: args.limit]

    backends = [b.strip() for b in args.backends.split(",") if b.strip()]
    summary = {}
    for be in backends:
        fn = BACKENDS.get(be)
        if not fn:
            print(f"unknown backend {be}")
            continue
        odir = out_root / be
        odir.mkdir(parents=True, exist_ok=True)
        rows = []
        for i, rel in enumerate(rels, 1):
            path = resolve_pdf(pdfs_root, rel)
            t0 = time.monotonic()
            row = {"pdf": rel, "backend": be, "ok": False}
            if path is None:
                row["error"] = "missing_pdf"
                rows.append(row)
                continue
            print(f"[{be} {i}/{len(rels)}] {rel}", flush=True)
            try:
                md = fn(path)
                (odir / _md_name(rel, 1, 1)).write_text(md, encoding="utf-8")
                row.update({"ok": True, "chars": len(md), "elapsed_s": round(time.monotonic() - t0, 3)})
            except Exception as e:
                row["error"] = f"{type(e).__name__}: {e}"
                row["traceback"] = traceback.format_exc()[-800:]
                (odir / _md_name(rel, 1, 1)).write_text("", encoding="utf-8")
                print(f"  FAIL {row['error']}", flush=True)
            rows.append(row)
        (odir / "parse_manifest.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
        ok = sum(1 for r in rows if r.get("ok"))
        summary[be] = {"ok": ok, "total": len(rows)}
        print(f"{be}: {ok}/{len(rows)}")
    (out_root / "baselines_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

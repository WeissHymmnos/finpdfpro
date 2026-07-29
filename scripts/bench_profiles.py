#!/usr/bin/env python3
"""Benchmark lite vs balanced profiles: wall time, peak RSS, table quality.

Usage:
  uv run python scripts/bench_profiles.py path/to.pdf --out /tmp/bench.json
"""

from __future__ import annotations

import argparse
import json
import resource
import time
from pathlib import Path

from finreportparser.config import load_config
from finreportparser.fusion.table_quality import score_table
from finreportparser.pipeline.orchestrator import parse_pdf
from finreportparser.types import BlockType


def peak_rss_mb() -> float:
    # ru_maxrss: bytes on macOS, KiB on Linux
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    import sys

    if sys.platform == "darwin":
        return rss / (1024 * 1024)
    return rss / 1024


def run_profile(pdf: Path, profile: str, out_dir: Path) -> dict:
    cfg = load_config(
        overrides={
            "profile": profile,
            "out_dir": str(out_dir),
            "resume": False,
            "cache_dir": str(out_dir / f".cache_{profile}"),
        }
    )
    t0 = time.perf_counter()
    doc = parse_pdf(pdf, cfg, out_dir=out_dir, resume=False)
    elapsed = time.perf_counter() - t0
    tables = [
        b
        for p in doc.pages
        for b in p.blocks
        if b.type == BlockType.TABLE and b.text
    ]
    scores = [score_table(b.text or "") for b in tables]
    sources = {}
    for b in tables:
        src = (b.metadata or {}).get("table_source", "unknown")
        sources[src] = sources.get(src, 0) + 1
    hf_hits = 0
    for p in doc.pages:
        for b in p.blocks:
            t = b.text or ""
            if "固收研究" == t.strip() or t.strip().startswith("免责声明和披露"):
                hf_hits += 1
    return {
        "profile": profile,
        "seconds": round(elapsed, 3),
        "peak_rss_mb": round(peak_rss_mb(), 1),
        "pages": len(doc.pages),
        "tables": len(tables),
        "table_score_mean": round(sum(scores) / len(scores), 3) if scores else 0.0,
        "table_score_max": round(max(scores), 3) if scores else 0.0,
        "table_sources": sources,
        "header_footer_residuals": hf_hits,
        "allow_structure": cfg.allow_structure,
        "allow_vlm": cfg.allow_vlm,
        "prefer_text_tables": cfg.prefer_text_tables,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--out", default="./bench_out")
    ap.add_argument(
        "--profiles",
        default="lite,balanced",
        help="comma-separated profiles",
    )
    args = ap.parse_args()
    pdf = Path(args.pdf)
    out_root = Path(args.out)
    out_root.mkdir(parents=True, exist_ok=True)
    results = []
    for prof in [p.strip() for p in args.profiles.split(",") if p.strip()]:
        print(f"=== profile={prof} ===", flush=True)
        r = run_profile(pdf, prof, out_root / prof)
        print(json.dumps(r, ensure_ascii=False, indent=2), flush=True)
        results.append(r)
    summary = {"pdf": str(pdf), "results": results}
    (out_root / "bench_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("wrote", out_root / "bench_summary.json")


if __name__ == "__main__":
    main()

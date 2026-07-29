#!/usr/bin/env python3
"""Real KnowledgeBase broker PDF benchmark for FinReportParser.

Reads a list of real broker PDF paths from `.sisyphus/evidence/kb-pdf-list.txt`,
runs `parse_pdf` in **fast** mode (CPU-only) on each, collects per-PDF timing
and extraction stats, and writes a JSON report + human-readable summary.

This is a production-style smoke benchmark — no ground-truth JSON required.

Usage:
    uv run python scripts/benchmark_kb_real.py
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
LIST_FILE = REPO_ROOT / ".sisyphus" / "evidence" / "kb-pdf-list.txt"
REPORT_JSON = REPO_ROOT / ".sisyphus" / "evidence" / "kb-benchmark-report.json"
SUMMARY_TXT = REPO_ROOT / ".sisyphus" / "evidence" / "kb-benchmark-summary.txt"
OUT_DIR = Path("/tmp/opencode/kb-bench-out")

SUCCESS_THRESHOLD = 0.80  # exit 0 if >=80% parse without exception


def load_pdf_list(list_file: Path) -> list[str]:
    if not list_file.exists():
        print(f"ERROR: PDF list file not found: {list_file}", file=sys.stderr)
        sys.exit(2)
    lines: list[str] = []
    for raw in list_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        lines.append(line)
    if not lines:
        print(f"ERROR: PDF list file is empty: {list_file}", file=sys.stderr)
        sys.exit(2)
    return lines


def file_size_kb(path: Path) -> float:
    try:
        return round(path.stat().st_size / 1024.0, 1)
    except OSError:
        return -1.0


def count_block_types(pages: list) -> dict[str, int]:
    counts: dict[str, int] = {
        "text": 0,
        "table": 0,
        "image": 0,
        "chart": 0,
        "mermaid": 0,
        "heading": 0,
        "header": 0,
        "footer": 0,
    }
    for page in pages:
        for block in page.blocks:
            btype = block.type.value if hasattr(block.type, "value") else str(block.type)
            counts[btype] = counts.get(btype, 0) + 1
    return counts


def total_text_chars(pages: list) -> int:
    total = 0
    for page in pages:
        for block in page.blocks:
            if block.text:
                total += len(block.text)
    return total


def metric_name_sample(metrics: list, n: int = 5) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for m in metrics:
        name = getattr(m, "name", None) or ""
        if name and name not in seen:
            seen.add(name)
            names.append(name)
        if len(names) >= n:
            break
    return names


def parse_single_pdf(pdf_path: Path, out_dir: Path, mode: str = "fast") -> dict[str, Any]:
    """Parse one PDF and return a result dict. Catches all exceptions."""
    from finreportparser.config import load_config
    from finreportparser.pipeline.orchestrator import parse_pdf

    result: dict[str, Any] = {
        "path": str(pdf_path),
        "name": pdf_path.name,
        "size_kb": file_size_kb(pdf_path),
        "pages": 0,
        "metrics_count": 0,
        "metric_names_sample": [],
        "table_blocks": 0,
        "text_blocks": 0,
        "block_counts": {},
        "toc_entries": 0,
        "quality": None,
        "total_text_chars": 0,
        "elapsed_sec": 0.0,
        "sec_per_page": 0.0,
        "error": None,
    }

    if not pdf_path.exists():
        result["error"] = f"File not found: {pdf_path}"
        return result

    # Use a per-PDF out subdir to avoid cache collisions
    per_pdf_out = out_dir / pdf_path.stem
    per_pdf_out.mkdir(parents=True, exist_ok=True)

    config = load_config(overrides={"mode": mode, "resume": False, "out_dir": str(per_pdf_out)})

    t0 = time.perf_counter()
    try:
        doc = parse_pdf(pdf_path, config=config, out_dir=per_pdf_out, resume=False)
    except Exception as exc:
        result["elapsed_sec"] = round(time.perf_counter() - t0, 3)
        result["error"] = f"{type(exc).__name__}: {exc}"
        result["error_traceback"] = traceback.format_exc(limit=4)
        return result

    elapsed = time.perf_counter() - t0
    result["elapsed_sec"] = round(elapsed, 3)

    pages = doc.pages or []
    result["pages"] = len(pages)
    result["sec_per_page"] = round(elapsed / max(1, len(pages)), 4)

    block_counts = count_block_types(pages)
    result["block_counts"] = block_counts
    result["text_blocks"] = block_counts.get("text", 0)
    result["table_blocks"] = block_counts.get("table", 0)

    result["metrics_count"] = len(doc.metrics or [])
    result["metric_names_sample"] = metric_name_sample(doc.metrics or [])

    result["toc_entries"] = len(doc.toc or [])

    result["quality"] = doc.quality if doc.quality else None

    result["total_text_chars"] = total_text_chars(pages)

    return result


def build_aggregate(results: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(results)
    successes = [r for r in results if r.get("error") is None]
    failures = [r for r in results if r.get("error") is not None]
    success_rate = len(successes) / total if total else 0.0

    total_pages = sum(r.get("pages", 0) for r in successes)
    total_elapsed = sum(r.get("elapsed_sec", 0) for r in successes)
    total_metrics = sum(r.get("metrics_count", 0) for r in successes)
    total_text_chars = sum(r.get("total_text_chars", 0) for r in successes)
    total_table_blocks = sum(r.get("table_blocks", 0) for r in successes)
    total_text_blocks = sum(r.get("text_blocks", 0) for r in successes)
    total_toc = sum(r.get("toc_entries", 0) for r in successes)

    mean_sec_per_page = total_elapsed / max(1, total_pages)

    return {
        "total_pdfs": total,
        "successes": len(successes),
        "failures": len(failures),
        "success_rate": round(success_rate, 4),
        "total_pages": total_pages,
        "total_elapsed_sec": round(total_elapsed, 3),
        "mean_sec_per_page": round(mean_sec_per_page, 4),
        "total_metrics": total_metrics,
        "total_text_chars": total_text_chars,
        "total_table_blocks": total_table_blocks,
        "total_text_blocks": total_text_blocks,
        "total_toc_entries": total_toc,
        "failed_files": [{"name": r["name"], "error": r.get("error", "")} for r in failures],
    }


def render_summary(results: list[dict[str, Any]], agg: dict[str, Any], mode: str = "fast") -> str:
    lines: list[str] = []
    lines.append("=" * 72)
    lines.append(f"KnowledgeBase Real Broker PDF Benchmark — FinReportParser ({mode} mode)")
    lines.append("=" * 72)
    lines.append("")
    lines.append(f"PDFs listed : {agg['total_pdfs']}")
    lines.append(f"Successes   : {agg['successes']}")
    lines.append(f"Failures    : {agg['failures']}")
    lines.append(f"Success rate: {agg['success_rate'] * 100:.1f}%")
    lines.append("")
    lines.append("Aggregate extraction:")
    lines.append(f"  Total pages         : {agg['total_pages']}")
    lines.append(f"  Total elapsed       : {agg['total_elapsed_sec']} s")
    lines.append(f"  Mean sec/page       : {agg['mean_sec_per_page']}")
    lines.append(f"  Total text blocks   : {agg['total_text_blocks']}")
    lines.append(f"  Total table blocks  : {agg['total_table_blocks']}")
    lines.append(f"  Total metrics       : {agg['total_metrics']}")
    lines.append(f"  Total TOC entries   : {agg['total_toc_entries']}")
    lines.append(f"  Total text chars    : {agg['total_text_chars']}")
    lines.append("")

    lines.append("-" * 72)
    header = (
        f"{'#':>2}  {'size_KB':>8}  {'pages':>5}  {'sec':>7}  {'s/pg':>6}  "
        f"{'txt':>6}  {'tbl':>4}  {'met':>4}  {'toc':>4}  {'chars':>8}  name"
    )
    lines.append(header)
    lines.append("-" * 72)
    for i, r in enumerate(results, 1):
        if r.get("error"):
            lines.append(
                f"{i:>2}  {r['size_kb']:>8.1f}  {'ERR':>5}  {r['elapsed_sec']:>7.3f}  "
                f"{'-':>6}  {'-':>6}  {'-':>4}  {'-':>4}  {'-':>4}  {'-':>8}  {r['name']}"
            )
            lines.append(f"     -> {r['error']}")
        else:
            lines.append(
                f"{i:>2}  {r['size_kb']:>8.1f}  {r['pages']:>5}  {r['elapsed_sec']:>7.3f}  "
                f"{r['sec_per_page']:>6.4f}  "
                f"{r['text_blocks']:>6}  {r['table_blocks']:>4}  {r['metrics_count']:>4}  "
                f"{r['toc_entries']:>4}  {r['total_text_chars']:>8}  {r['name']}"
            )
    lines.append("-" * 72)
    lines.append("")

    if agg["failed_files"]:
        lines.append("Failures:")
        for f in agg["failed_files"]:
            lines.append(f"  - {f['name']}: {f['error']}")
        lines.append("")

    lines.append(f"Threshold: exit 0 if success_rate >= {SUCCESS_THRESHOLD * 100:.0f}%")
    lines.append(f"Result   : {'PASS' if agg['success_rate'] >= SUCCESS_THRESHOLD else 'FAIL'}")
    lines.append("=" * 72)
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Real KnowledgeBase broker PDF benchmark for FinReportParser.")
    parser.add_argument(
        "--mode",
        choices=["fast", "balanced", "max-quality"],
        default="fast",
        help="Processing mode (default: fast)",
    )
    parser.add_argument(
        "--list-file",
        type=str,
        default=str(LIST_FILE),
        help=f"Path to the PDF list file (default: {LIST_FILE})",
    )
    parser.add_argument(
        "--out-dir",
        type=str,
        default="/tmp/opencode/kb-bench-out",
        help="Base output directory (default: /tmp/opencode/kb-bench-out)",
    )
    args = parser.parse_args()

    mode = args.mode
    list_file = Path(args.list_file)
    base_out_dir = Path(args.out_dir)
    out_dir = base_out_dir / mode

    out_dir.mkdir(parents=True, exist_ok=True)

    pdf_paths_str = load_pdf_list(list_file)
    print(f"[benchmark_kb_real] Loaded {len(pdf_paths_str)} PDF paths from {list_file}")

    results: list[dict[str, Any]] = []
    for idx, p_str in enumerate(pdf_paths_str, 1):
        pdf_path = Path(p_str)
        print(f"[{idx}/{len(pdf_paths_str)}] Parsing: {pdf_path.name}")
        r = parse_single_pdf(pdf_path, out_dir, mode=mode)
        results.append(r)
        if r.get("error"):
            print(f"    ERROR after {r['elapsed_sec']}s: {r['error']}")
        else:
            print(
                f"    OK  pages={r['pages']}  elapsed={r['elapsed_sec']}s  "
                f"sec/pg={r['sec_per_page']}  metrics={r['metrics_count']}  "
                f"tables={r['table_blocks']}  chars={r['total_text_chars']}"
            )

    agg = build_aggregate(results)

    report = {
        "mode": mode,
        "list_file": str(list_file),
        "out_dir": str(out_dir),
        "results": results,
        "aggregate": agg,
    }

    if mode == "fast":
        report_json_path = REPORT_JSON
        summary_txt_path = SUMMARY_TXT
    else:
        report_json_path = REPO_ROOT / ".sisyphus" / "evidence" / f"kb-benchmark-{mode}-report.json"
        summary_txt_path = REPO_ROOT / ".sisyphus" / "evidence" / f"kb-benchmark-{mode}-summary.txt"

    report_json_path.parent.mkdir(parents=True, exist_ok=True)
    report_json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[benchmark_kb_real] Wrote JSON report: {report_json_path}")

    summary = render_summary(results, agg, mode=mode)
    summary_txt_path.parent.mkdir(parents=True, exist_ok=True)
    summary_txt_path.write_text(summary, encoding="utf-8")
    print(f"[benchmark_kb_real] Wrote summary: {summary_txt_path}")

    print()
    print(summary)

    ok = agg["success_rate"] >= SUCCESS_THRESHOLD
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

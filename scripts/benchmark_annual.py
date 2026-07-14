#!/usr/bin/env python3
"""Annual-report benchmark harness for FinReportParser.

Reads PDF paths from ``data/annual/pdf-list.txt``, runs ``parse_pdf`` in the
specified mode on each, collects per-PDF timing and extraction stats, compares
extracted metrics against ground-truth values in ``data/annual/ground_truth.json``,
and writes a JSON report + human-readable summary.

Usage::

    uv run python scripts/benchmark_annual.py --mode fast
    uv run python scripts/benchmark_annual.py --mode fast --max-pages 15
    uv run python scripts/benchmark_annual.py --mode balanced
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
LIST_FILE = REPO_ROOT / "data" / "annual" / "pdf-list.txt"
GROUND_TRUTH_FILE = REPO_ROOT / "data" / "annual" / "ground_truth.json"
EVIDENCE_DIR = REPO_ROOT / ".sisyphus" / "evidence"
OUT_DIR = Path("/tmp/opencode/annual-bench-out")

SUCCESS_THRESHOLD = 0.80
VALUE_MATCH_TOLERANCE = 0.05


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


def load_ground_truth(gt_file: Path) -> dict[str, dict[str, Any]]:
    if not gt_file.exists():
        print(f"WARNING: Ground-truth file not found: {gt_file}", file=sys.stderr)
        return {}
    data = json.loads(gt_file.read_text(encoding="utf-8"))
    return {pdf["filename"]: pdf for pdf in data.get("pdfs", [])}


def file_size_kb(path: Path) -> float:
    try:
        return round(path.stat().st_size / 1024.0, 1)
    except OSError:
        return -1.0


def count_block_types(pages: list) -> dict[str, int]:
    counts: dict[str, int] = {
        "text": 0, "table": 0, "image": 0, "chart": 0,
        "mermaid": 0, "heading": 0, "header": 0, "footer": 0,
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


def metric_name_sample(metrics: list, n: int = 10) -> list[str]:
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


def compare_metrics(
    extracted_metrics: list,
    gt_metrics: list[dict[str, Any]],
    tolerance: float = VALUE_MATCH_TOLERANCE,
) -> dict[str, Any]:
    extracted_by_name: dict[str, list] = {}
    for m in extracted_metrics:
        name = getattr(m, "name", None) or ""
        if name:
            extracted_by_name.setdefault(name, []).append(m)

    details: list[dict[str, Any]] = []
    found_count = 0
    value_matched_count = 0

    for gt in gt_metrics:
        gt_name = gt["name"]
        gt_value = gt["value"]
        detail: dict[str, Any] = {
            "gt_name": gt_name,
            "gt_value": gt_value,
            "gt_unit": gt.get("unit", ""),
            "found": False,
            "value_matched": False,
            "extracted_value": None,
        }

        candidates = extracted_by_name.get(gt_name, [])
        if candidates:
            detail["found"] = True
            found_count += 1
            best_match = None
            best_diff = float("inf")
            for m in candidates:
                m_val = getattr(m, "value", None)
                if m_val is None:
                    continue
                try:
                    m_val = float(m_val)
                except (TypeError, ValueError):
                    continue
                if gt_value != 0:
                    rel_diff = abs(m_val - gt_value) / abs(gt_value)
                else:
                    rel_diff = abs(m_val)
                if rel_diff < best_diff:
                    best_diff = rel_diff
                    best_match = m_val
            if best_match is not None:
                detail["extracted_value"] = best_match
                if best_diff <= tolerance:
                    detail["value_matched"] = True
                    value_matched_count += 1

        details.append(detail)

    return {
        "gt_count": len(gt_metrics),
        "found_count": found_count,
        "value_matched_count": value_matched_count,
        "details": details,
    }


def parse_single_pdf(
    pdf_path: Path,
    out_dir: Path,
    mode: str = "fast",
    max_pages: int | None = None,
) -> dict[str, Any]:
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
        "max_pages": max_pages,
        "_extracted_metrics": [],
    }

    if not pdf_path.exists():
        result["error"] = f"File not found: {pdf_path}"
        return result

    per_pdf_out = out_dir / pdf_path.stem
    per_pdf_out.mkdir(parents=True, exist_ok=True)

    config_overrides: dict[str, Any] = {
        "mode": mode,
        "resume": False,
        "out_dir": str(per_pdf_out),
    }

    config = load_config(overrides=config_overrides)

    actual_pdf_path = pdf_path
    temp_pdf: Path | None = None
    if max_pages is not None:
        import pymupdf
        src_doc = pymupdf.open(pdf_path)
        if len(src_doc) > max_pages:
            temp_dir = Path(tempfile.mkdtemp(prefix="annual_bench_"))
            temp_pdf = temp_dir / pdf_path.name
            new_doc = pymupdf.open()
            new_doc.insert_pdf(src_doc, from_page=0, to_page=max_pages - 1)
            new_doc.save(str(temp_pdf))
            new_doc.close()
            actual_pdf_path = temp_pdf
        src_doc.close()

    t0 = time.perf_counter()
    try:
        doc = parse_pdf(actual_pdf_path, config=config, out_dir=per_pdf_out, resume=False)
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
    result["_extracted_metrics"] = doc.metrics or []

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

    gt_total = sum(r.get("gt_comparison", {}).get("gt_count", 0) for r in successes if r.get("gt_comparison"))
    gt_found = sum(r.get("gt_comparison", {}).get("found_count", 0) for r in successes if r.get("gt_comparison"))
    gt_value_matched = sum(r.get("gt_comparison", {}).get("value_matched_count", 0) for r in successes if r.get("gt_comparison"))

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
        "gt_total_metrics": gt_total,
        "gt_found_count": gt_found,
        "gt_value_matched_count": gt_value_matched,
        "gt_found_rate": round(gt_found / max(1, gt_total), 4),
        "gt_value_match_rate": round(gt_value_matched / max(1, gt_total), 4),
        "failed_files": [{"name": r["name"], "error": r.get("error", "")} for r in failures],
    }


def render_summary(
    results: list[dict[str, Any]],
    agg: dict[str, Any],
    mode: str = "fast",
    max_pages: int | None = None,
) -> str:
    lines: list[str] = []
    lines.append("=" * 80)
    pages_note = f" (max_pages={max_pages})" if max_pages else ""
    lines.append(f"Annual-Report Benchmark — FinReportParser ({mode} mode{pages_note})")
    lines.append("=" * 80)
    lines.append("")
    lines.append(f"PDFs listed : {agg['total_pdfs']}")
    lines.append(f"Successes   : {agg['successes']}")
    lines.append(f"Failures    : {agg['failures']}")
    lines.append(f"Success rate: {agg['success_rate']*100:.1f}%")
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
    lines.append("Ground-truth comparison:")
    lines.append(f"  GT metrics total    : {agg['gt_total_metrics']}")
    lines.append(f"  GT found count      : {agg['gt_found_count']}")
    lines.append(f"  GT value matched    : {agg['gt_value_matched_count']}")
    lines.append(f"  GT found rate       : {agg['gt_found_rate']*100:.1f}%")
    lines.append(f"  GT value match rate : {agg['gt_value_match_rate']*100:.1f}%")
    lines.append("")

    lines.append("-" * 80)
    header = (
        f"{'#':>2}  {'size_KB':>8}  {'pages':>5}  {'sec':>7}  {'s/pg':>6}  "
        f"{'txt':>6}  {'tbl':>4}  {'met':>4}  {'toc':>4}  {'gt_f':>4}  {'gt_v':>4}  name"
    )
    lines.append(header)
    lines.append("-" * 80)
    for i, r in enumerate(results, 1):
        if r.get("error"):
            lines.append(
                f"{i:>2}  {r['size_kb']:>8.1f}  {'ERR':>5}  {r['elapsed_sec']:>7.3f}  "
                f"{'-':>6}  {'-':>6}  {'-':>4}  {'-':>4}  {'-':>4}  {'-':>4}  {'-':>4}  {r['name']}"
            )
            lines.append(f"     -> {r['error']}")
        else:
            gt = r.get("gt_comparison") or {}
            gt_f = gt.get("found_count", 0)
            gt_v = gt.get("value_matched_count", 0)
            lines.append(
                f"{i:>2}  {r['size_kb']:>8.1f}  {r['pages']:>5}  {r['elapsed_sec']:>7.3f}  "
                f"{r['sec_per_page']:>6.4f}  {r['text_blocks']:>6}  {r['table_blocks']:>4}  "
                f"{r['metrics_count']:>4}  {r['toc_entries']:>4}  {gt_f:>4}  {gt_v:>4}  {r['name']}"
            )
    lines.append("-" * 80)
    lines.append("")

    for r in results:
        if r.get("error"):
            continue
        gt = r.get("gt_comparison") or {}
        if not gt or not gt.get("details"):
            continue
        lines.append(f"  [{r['name']}]")
        for d in gt["details"]:
            status = "FOUND+MATCH" if d["value_matched"] else ("FOUND" if d["found"] else "MISS")
            ext_val = d.get("extracted_value")
            ext_str = f" ext={ext_val}" if ext_val is not None else ""
            lines.append(f"    {status:>12}  {d['gt_name']:>12}  gt={d['gt_value']}{ext_str}")
        lines.append("")

    if agg["failed_files"]:
        lines.append("Failures:")
        for f in agg["failed_files"]:
            lines.append(f"  - {f['name']}: {f['error']}")
        lines.append("")

    lines.append(f"Threshold: exit 0 if success_rate >= {SUCCESS_THRESHOLD*100:.0f}%")
    lines.append(f"Result   : {'PASS' if agg['success_rate'] >= SUCCESS_THRESHOLD else 'FAIL'}")
    lines.append("=" * 80)
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Annual-report benchmark harness for FinReportParser."
    )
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
        "--ground-truth",
        type=str,
        default=str(GROUND_TRUTH_FILE),
        help=f"Path to ground-truth JSON (default: {GROUND_TRUTH_FILE})",
    )
    parser.add_argument(
        "--out-dir",
        type=str,
        default="/tmp/opencode/annual-bench-out",
        help="Base output directory (default: /tmp/opencode/annual-bench-out)",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="Max pages to parse per PDF (default: all pages). "
        "Use for CI smoke tests on large annual reports.",
    )
    args = parser.parse_args()

    mode = args.mode
    list_file = Path(args.list_file)
    gt_file = Path(args.ground_truth)
    base_out_dir = Path(args.out_dir)
    out_dir = base_out_dir / mode

    out_dir.mkdir(parents=True, exist_ok=True)

    pdf_paths_str = load_pdf_list(list_file)
    print(f"[benchmark_annual] Loaded {len(pdf_paths_str)} PDF paths from {list_file}")

    ground_truth = load_ground_truth(gt_file)
    if ground_truth:
        print(f"[benchmark_annual] Loaded ground-truth for {len(ground_truth)} PDFs from {gt_file}")
    else:
        print("[benchmark_annual] No ground-truth loaded — skipping GT comparison")

    max_pages = args.max_pages
    if max_pages:
        print(f"[benchmark_annual] max_pages={max_pages} (smoke mode)")

    results: list[dict[str, Any]] = []
    for idx, p_str in enumerate(pdf_paths_str, 1):
        pdf_path = REPO_ROOT / "data" / "annual" / p_str if not Path(p_str).is_absolute() else Path(p_str)
        print(f"[{idx}/{len(pdf_paths_str)}] Parsing: {pdf_path.name}")
        r = parse_single_pdf(pdf_path, out_dir, mode=mode, max_pages=max_pages)
        results.append(r)
        if r.get("error"):
            print(f"    ERROR after {r['elapsed_sec']}s: {r['error']}")
        else:
            print(
                f"    OK  pages={r['pages']}  elapsed={r['elapsed_sec']}s  "
                f"sec/pg={r['sec_per_page']}  metrics={r['metrics_count']}  "
                f"tables={r['table_blocks']}  chars={r['total_text_chars']}"
            )

    for r in results:
        if r.get("error"):
            r["gt_comparison"] = None
            continue
        gt_entry = ground_truth.get(r["name"])
        if not gt_entry:
            r["gt_comparison"] = None
            continue
        r["gt_comparison"] = compare_metrics(
            r.pop("_extracted_metrics", []),
            gt_entry["metrics"],
        )

    for r in results:
        r.pop("_extracted_metrics", None)

    agg = build_aggregate(results)

    report = {
        "mode": mode,
        "max_pages": max_pages,
        "list_file": str(list_file),
        "ground_truth_file": str(gt_file),
        "out_dir": str(out_dir),
        "results": results,
        "aggregate": agg,
    }

    if mode == "fast" and max_pages is None:
        report_json_path = EVIDENCE_DIR / "v020-annual-benchmark-fast-report.json"
    else:
        suffix = f"-{mode}"
        if max_pages is not None:
            suffix += f"-max{max_pages}"
        report_json_path = EVIDENCE_DIR / f"v020-annual-benchmark{suffix}-report.json"

    report_json_path.parent.mkdir(parents=True, exist_ok=True)
    report_json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[benchmark_annual] Wrote JSON report: {report_json_path}")

    summary = render_summary(results, agg, mode=mode, max_pages=max_pages)
    summary_txt_path = report_json_path.with_suffix(".txt")
    summary_txt_path.parent.mkdir(parents=True, exist_ok=True)
    summary_txt_path.write_text(summary, encoding="utf-8")
    print(f"[benchmark_annual] Wrote summary: {summary_txt_path}")

    print()
    print(summary)

    ok = agg["success_rate"] >= SUCCESS_THRESHOLD
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

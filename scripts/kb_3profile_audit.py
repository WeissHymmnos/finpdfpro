#!/usr/bin/env python3
"""Multi-profile KnowledgeBase parse audit (≥100 runs across lite/balanced/quality).

Reads a PDF list, parses each file with each requested profile, records machine-
readable per-run metrics (timing, blocks, table scores, emptiness, crashes),
and writes a rollup report + human summary.

Usage:
  uv run python scripts/kb_3profile_audit.py \\
    --list-file /path/to/kb_sample_list.txt \\
    --scratch /tmp/scratch \\
    --report-name kb_3profile_report.json

Resume: re-running the same command skips completed (path, profile) pairs found
in an existing report (unless --no-resume).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import traceback
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent

# Heuristic signals for residual header/footer / disclaimer noise in body text
_HF_LINE_RE = re.compile(
    r"(?:"
    r"^固收研究\s*$"
    r"|免责声明"
    r"|请仔细阅读本报告末页"
    r"|本报告仅供"
    r"|证券研究报告"
    r"|www\.\w+\.com\.cn"
    r"|第\s*\d+\s*页\s*/\s*共\s*\d+\s*页"
    r")",
    re.M,
)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_GARBLED_RE = re.compile(r"(?:�|\?{3,}|□{2,}|▢|⬚)")


def load_pdf_list(list_file: Path) -> list[str]:
    lines: list[str] = []
    for raw in list_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        lines.append(line)
    if not lines:
        raise SystemExit(f"ERROR: empty PDF list: {list_file}")
    return lines


def file_size_kb(path: Path) -> float:
    try:
        return round(path.stat().st_size / 1024.0, 1)
    except OSError:
        return -1.0


def count_block_types(pages: list) -> dict[str, int]:
    counts: dict[str, int] = {}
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


def collect_quality_signals(doc: Any) -> dict[str, Any]:
    """Derive lightweight quality signals from a parsed DocumentResult."""
    from finreportparser.fusion.table_quality import score_table
    from finreportparser.types import BlockType

    pages = doc.pages or []
    tables = [b for p in pages for b in p.blocks if b.type == BlockType.TABLE and (b.text or "").strip()]
    scores = [score_table(b.text or "") for b in tables]
    table_sources: Counter[str] = Counter()
    for b in tables:
        src = (b.metadata or {}).get("table_source", "unknown")
        table_sources[src] += 1

    text_blob_parts: list[str] = []
    formula_blocks = 0
    heading_blocks = 0
    empty_text_blocks = 0
    text_blocks = 0
    for p in pages:
        for b in p.blocks:
            t = b.type.value if hasattr(b.type, "value") else str(b.type)
            if t in ("text", "heading", "paragraph"):
                text_blocks += 1
                if not (b.text or "").strip():
                    empty_text_blocks += 1
                else:
                    text_blob_parts.append(b.text or "")
            if t == "heading":
                heading_blocks += 1
            if t in ("formula", "equation") or (b.metadata or {}).get("is_formula"):
                formula_blocks += 1
            # also count latex-ish text blocks
            bt = b.text or ""
            if "$" in bt and any(c in bt for c in ("\\", "frac", "sum", "_{", "^{")):
                formula_blocks += 1

    blob = "\n".join(text_blob_parts)
    cjk = len(_CJK_RE.findall(blob))
    garbled = len(_GARBLED_RE.findall(blob))
    hf_hits = len(_HF_LINE_RE.findall(blob))
    # also scan full markdown if available
    md = getattr(doc, "markdown", None) or ""
    if isinstance(md, str) and md:
        hf_hits = max(hf_hits, len(_HF_LINE_RE.findall(md)))
        garbled = max(garbled, len(_GARBLED_RE.findall(md)))

    chars = sum(len(s) for s in text_blob_parts)
    pages_n = max(1, len(pages))
    chars_per_page = chars / pages_n
    near_empty = chars < 80 or chars_per_page < 15

    mean_table = round(sum(scores) / len(scores), 4) if scores else None
    min_table = round(min(scores), 4) if scores else None
    low_table = sum(1 for s in scores if s < 0.45)

    return {
        "table_count": len(tables),
        "table_score_mean": mean_table,
        "table_score_min": min_table,
        "table_score_low_count": low_table,
        "table_sources": dict(table_sources),
        "formula_blocks": formula_blocks,
        "heading_blocks": heading_blocks,
        "text_blocks": text_blocks,
        "empty_text_blocks": empty_text_blocks,
        "total_text_chars": chars,
        "chars_per_page": round(chars_per_page, 1),
        "near_empty": near_empty,
        "cjk_char_count": cjk,
        "garbled_hits": garbled,
        "header_footer_hits": hf_hits,
        "quality_field": doc.quality if getattr(doc, "quality", None) else None,
    }


def parse_one(
    pdf_path: Path,
    profile: str,
    out_root: Path,
    *,
    max_pages: int = 0,
    write_files: bool = True,
) -> dict[str, Any]:
    """Parse one PDF with one profile; never raises."""
    from finreportparser.config import load_config
    from finreportparser.output import write_document
    from finreportparser.pipeline.orchestrator import parse_pdf

    result: dict[str, Any] = {
        "path": str(pdf_path),
        "name": pdf_path.name,
        "profile": profile,
        "size_kb": file_size_kb(pdf_path),
        "success": False,
        "error": None,
        "error_type": None,
        "elapsed_sec": 0.0,
        "pages": 0,
        "sec_per_page": 0.0,
        "block_counts": {},
        "signals": {},
        "out_md": None,
        "out_json": None,
        "max_pages": max_pages,
    }
    if not pdf_path.exists():
        result["error"] = f"File not found: {pdf_path}"
        result["error_type"] = "FileNotFound"
        return result

    per = out_root / profile / pdf_path.stem[:80]
    per.mkdir(parents=True, exist_ok=True)
    overrides: dict[str, Any] = {
        "profile": profile,
        "out_dir": str(per),
        "resume": False,
        "cache_dir": str(per / ".cache"),
    }
    if max_pages and max_pages > 0:
        overrides["max_pages"] = max_pages
    # quality profile can pull heavy VLM; if deps missing, still attempt and record error
    try:
        config = load_config(overrides=overrides)
    except Exception as exc:
        result["error"] = f"ConfigError: {exc}"
        result["error_type"] = "ConfigError"
        return result

    t0 = time.perf_counter()
    try:
        doc = parse_pdf(pdf_path, config=config, out_dir=per, resume=False)
        if write_files:
            md_path, json_path = write_document(
                doc, out_dir=per, stem=pdf_path.stem[:80], sidecar=False, pdf_path=pdf_path
            )
            result["out_md"] = str(md_path)
            result["out_json"] = str(json_path)
    except Exception as exc:
        result["elapsed_sec"] = round(time.perf_counter() - t0, 3)
        result["error"] = f"{type(exc).__name__}: {exc}"
        result["error_type"] = type(exc).__name__
        result["error_traceback"] = traceback.format_exc(limit=6)
        return result

    elapsed = time.perf_counter() - t0
    result["elapsed_sec"] = round(elapsed, 3)
    pages = doc.pages or []
    result["pages"] = len(pages)
    result["sec_per_page"] = round(elapsed / max(1, len(pages)), 4)
    result["block_counts"] = count_block_types(pages)
    try:
        result["signals"] = collect_quality_signals(doc)
    except Exception as exc:
        result["signals"] = {"signal_error": f"{type(exc).__name__}: {exc}"}
    result["success"] = True

    if not result.get("out_md"):
        for p in per.rglob("*.md"):
            if ".cache" not in p.parts:
                result["out_md"] = str(p)
                break
    if not result.get("out_json"):
        for p in per.rglob("*.json"):
            if ".cache" not in p.parts and "report" not in p.name:
                result["out_json"] = str(p)
                break
    return result


def run_key(r: dict[str, Any]) -> str:
    return f"{r.get('path', '')}|{r.get('profile', '')}"


def parse_one_with_timeout(
    pdf_path: Path,
    profile: str,
    out_root: Path,
    *,
    max_pages: int = 0,
    write_files: bool = True,
    timeout_sec: int = 180,
) -> dict[str, Any]:
    """Run parse_one in a child process; hard-kill on timeout (structure hangs)."""
    import multiprocessing as mp

    q: mp.Queue = mp.Queue()

    def _worker(queue: mp.Queue) -> None:
        try:
            res = parse_one(
                pdf_path,
                profile,
                out_root,
                max_pages=max_pages,
                write_files=write_files,
            )
            queue.put(res)
        except Exception as exc:
            queue.put(
                {
                    "path": str(pdf_path),
                    "name": pdf_path.name,
                    "profile": profile,
                    "size_kb": file_size_kb(pdf_path),
                    "success": False,
                    "error": f"{type(exc).__name__}: {exc}",
                    "error_type": type(exc).__name__,
                    "elapsed_sec": 0.0,
                    "pages": 0,
                    "sec_per_page": 0.0,
                    "block_counts": {},
                    "signals": {},
                    "out_md": None,
                    "out_json": None,
                    "max_pages": max_pages,
                }
            )

    t0 = time.perf_counter()
    proc = mp.Process(target=_worker, args=(q,), daemon=True)
    proc.start()
    proc.join(timeout=timeout_sec)
    if proc.is_alive():
        proc.terminate()
        proc.join(timeout=5)
        if proc.is_alive():
            proc.kill()
            proc.join(timeout=2)
        elapsed = round(time.perf_counter() - t0, 3)
        return {
            "path": str(pdf_path),
            "name": pdf_path.name,
            "profile": profile,
            "size_kb": file_size_kb(pdf_path),
            "success": False,
            "error": f"TimeoutError: exceeded {timeout_sec}s",
            "error_type": "TimeoutError",
            "elapsed_sec": elapsed,
            "pages": 0,
            "sec_per_page": 0.0,
            "block_counts": {},
            "signals": {},
            "out_md": None,
            "out_json": None,
            "max_pages": max_pages,
        }
    try:
        return q.get_nowait()
    except Exception:
        elapsed = round(time.perf_counter() - t0, 3)
        return {
            "path": str(pdf_path),
            "name": pdf_path.name,
            "profile": profile,
            "size_kb": file_size_kb(pdf_path),
            "success": False,
            "error": "WorkerExited: no result returned",
            "error_type": "WorkerExited",
            "elapsed_sec": elapsed,
            "pages": 0,
            "sec_per_page": 0.0,
            "block_counts": {},
            "signals": {},
            "out_md": None,
            "out_json": None,
            "max_pages": max_pages,
        }


def aggregate(results: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(results)
    ok = [r for r in results if r.get("success")]
    fail = [r for r in results if not r.get("success")]
    by_profile: dict[str, dict[str, Any]] = {}
    for prof in sorted({r.get("profile") for r in results}):
        subset = [r for r in results if r.get("profile") == prof]
        sok = [r for r in subset if r.get("success")]
        near_empty = sum(1 for r in sok if (r.get("signals") or {}).get("near_empty"))
        low_tbl = sum(1 for r in sok if (r.get("signals") or {}).get("table_score_low_count", 0) > 0)
        mean_chars = (
            round(sum((r.get("signals") or {}).get("total_text_chars", 0) for r in sok) / max(1, len(sok)))
            if sok
            else 0
        )
        mean_tbl_score_vals = [
            (r.get("signals") or {}).get("table_score_mean")
            for r in sok
            if (r.get("signals") or {}).get("table_score_mean") is not None
        ]
        by_profile[prof] = {
            "runs": len(subset),
            "successes": len(sok),
            "failures": len(subset) - len(sok),
            "success_rate": round(len(sok) / max(1, len(subset)), 4),
            "near_empty_count": near_empty,
            "runs_with_low_table_score": low_tbl,
            "mean_text_chars": mean_chars,
            "mean_table_score": round(sum(mean_tbl_score_vals) / len(mean_tbl_score_vals), 4)
            if mean_tbl_score_vals
            else None,
            "mean_elapsed_sec": round(sum(r.get("elapsed_sec", 0) for r in subset) / max(1, len(subset)), 3),
            "error_types": dict(Counter(r.get("error_type") or "unknown" for r in subset if not r.get("success"))),
        }

    return {
        "total_runs": total,
        "successes": len(ok),
        "failures": len(fail),
        "success_rate": round(len(ok) / max(1, total), 4),
        "profiles": sorted({r.get("profile") for r in results}),
        "by_profile": by_profile,
        "failed": [{"path": r["path"], "profile": r["profile"], "error": r.get("error")} for r in fail],
    }


def render_summary(report: dict[str, Any]) -> str:
    agg = report["aggregate"]
    lines = [
        "=" * 72,
        "KB 3-profile parse audit",
        "=" * 72,
        f"list_file : {report.get('list_file')}",
        f"profiles  : {', '.join(report.get('profiles') or [])}",
        f"total runs: {agg['total_runs']}",
        f"successes : {agg['successes']} ({agg['success_rate'] * 100:.1f}%)",
        f"failures  : {agg['failures']}",
        "",
        "Per profile:",
    ]
    for prof, stats in (agg.get("by_profile") or {}).items():
        lines.append(
            f"  [{prof}] runs={stats['runs']} ok={stats['successes']} "
            f"rate={stats['success_rate'] * 100:.1f}% "
            f"near_empty={stats['near_empty_count']} "
            f"low_table={stats['runs_with_low_table_score']} "
            f"mean_chars={stats['mean_text_chars']} "
            f"mean_tbl={stats['mean_table_score']} "
            f"mean_sec={stats['mean_elapsed_sec']}"
        )
        if stats.get("error_types"):
            lines.append(f"         errors={stats['error_types']}")
    lines.append("")
    if agg.get("failed"):
        lines.append("Failures (first 20):")
        for f in agg["failed"][:20]:
            lines.append(f"  - [{f['profile']}] {Path(f['path']).name}: {f['error']}")
    lines.append("=" * 72)
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="KB multi-profile parse audit")
    ap.add_argument("--list-file", required=True, help="PDF list (one path per line)")
    ap.add_argument("--scratch", required=True, help="Scratch/output root for reports and parse outs")
    ap.add_argument("--profiles", default="lite,balanced,quality", help="comma-separated profiles")
    ap.add_argument("--report-name", default="kb_3profile_report.json")
    ap.add_argument("--limit", type=int, default=0, help="limit number of PDFs (0=all)")
    ap.add_argument(
        "--max-pages",
        type=int,
        default=12,
        help="cap pages per PDF for audit speed (0=all; default 12)",
    )
    ap.add_argument("--no-write-files", action="store_true", help="skip writing md/json artifacts")
    ap.add_argument(
        "--timeout-sec",
        type=int,
        default=180,
        help="hard timeout per (pdf,profile) run in seconds (0=disable; default 180)",
    )
    ap.add_argument(
        "--profile-first",
        action="store_true",
        help="run all PDFs for profile1 then profile2... (faster lite-first progress)",
    )
    ap.add_argument("--no-resume", action="store_true")
    ap.add_argument("--save-every", type=int, default=1, help="persist report every N new runs")
    args = ap.parse_args()

    scratch = Path(args.scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    out_root = scratch / "parse_outs"
    out_root.mkdir(parents=True, exist_ok=True)
    report_path = scratch / args.report_name
    summary_path = scratch / args.report_name.replace(".json", "_summary.txt")

    profiles = [p.strip() for p in args.profiles.split(",") if p.strip()]
    pdfs = load_pdf_list(Path(args.list_file))
    if args.limit and args.limit > 0:
        pdfs = pdfs[: args.limit]

    results: list[dict[str, Any]] = []
    done: set[str] = set()
    if not args.no_resume and report_path.exists():
        try:
            prev = json.loads(report_path.read_text(encoding="utf-8"))
            for r in prev.get("results") or []:
                results.append(r)
                done.add(run_key(r))
            print(f"[resume] loaded {len(results)} prior runs from {report_path}", flush=True)
        except Exception as exc:
            print(f"[resume] ignore broken report: {exc}", flush=True)
            results = []
            done = set()

    jobs: list[tuple[str, str]] = []
    if args.profile_first:
        for prof in profiles:
            for path in pdfs:
                jobs.append((path, prof))
    else:
        for path in pdfs:
            for prof in profiles:
                jobs.append((path, prof))

    pending = [(p, pr) for p, pr in jobs if f"{p}|{pr}" not in done]
    print(
        f"[kb_3profile_audit] pdfs={len(pdfs)} profiles={profiles} "
        f"jobs={len(jobs)} pending={len(pending)} timeout={args.timeout_sec}s "
        f"max_pages={args.max_pages}",
        flush=True,
    )

    new_count = 0
    for idx, (path, prof) in enumerate(pending, 1):
        pdf = Path(path)
        print(f"[{idx}/{len(pending)}] {prof}: {pdf.name}", flush=True)
        if args.timeout_sec and args.timeout_sec > 0:
            r = parse_one_with_timeout(
                pdf,
                prof,
                out_root,
                max_pages=args.max_pages,
                write_files=not args.no_write_files,
                timeout_sec=args.timeout_sec,
            )
        else:
            r = parse_one(
                pdf,
                prof,
                out_root,
                max_pages=args.max_pages,
                write_files=not args.no_write_files,
            )
        results.append(r)
        new_count += 1
        if r.get("success"):
            sig = r.get("signals") or {}
            print(
                f"    OK pages={r['pages']} sec={r['elapsed_sec']} "
                f"chars={sig.get('total_text_chars')} tables={sig.get('table_count')} "
                f"tbl_mean={sig.get('table_score_mean')} near_empty={sig.get('near_empty')}",
                flush=True,
            )
        else:
            print(f"    ERR {r.get('error')}", flush=True)

        if new_count % max(1, args.save_every) == 0:
            report = {
                "list_file": str(args.list_file),
                "profiles": profiles,
                "scratch": str(scratch),
                "results": results,
                "aggregate": aggregate(results),
            }
            report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    report = {
        "list_file": str(args.list_file),
        "profiles": profiles,
        "scratch": str(scratch),
        "results": results,
        "aggregate": aggregate(results),
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = render_summary(report)
    summary_path.write_text(summary, encoding="utf-8")
    print(summary, flush=True)
    print(f"wrote {report_path}", flush=True)
    print(f"wrote {summary_path}", flush=True)

    # Gate-ish: need ≥100 entries and all three profiles present when requested
    agg = report["aggregate"]
    if agg["total_runs"] < 100:
        print(f"WARNING: only {agg['total_runs']} runs (<100)", flush=True)
        return 2
    for p in profiles:
        if p not in (agg.get("profiles") or []):
            print(f"WARNING: missing profile {p}", flush=True)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

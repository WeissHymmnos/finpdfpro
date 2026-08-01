#!/usr/bin/env python3
"""Vertical evaluation harness for Chinese financial research PDF fixtures.

Calls only the shipped parse path: ``load_config`` + ``parse_pdf``.
Writes machine-readable metrics JSON and a short human summary.

Usage::

    # Default: lite on sample_* + broker fixtures, write to ./output/vertical_eval/
    uv run python scripts/eval_vertical.py

    # Explicit profiles / out dir
    uv run python scripts/eval_vertical.py --profiles lite,balanced --out /tmp/vertical_eval

Exit code 0 when every non-blank fixture parses without crash and every
table-bearing fixture yields ≥1 TABLE under lite (blank fixture exempt).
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
FIXTURES = REPO_ROOT / "tests" / "fixtures"
BROKER = FIXTURES / "broker"

# Digital fixtures that must produce tables under lite
TABLE_BEARING_NAMES = frozenset(
    {
        "sample_digital.pdf",
        "broker_01.pdf",
        "broker_02.pdf",
        "broker_03.pdf",
        "broker_04.pdf",
        "broker_05.pdf",
    }
)
BLANK_NAMES = frozenset({"sample_blank.pdf"})


def _discover_pdfs() -> list[Path]:
    pdfs: list[Path] = []
    for p in sorted(FIXTURES.glob("sample_*.pdf")):
        pdfs.append(p)
    if BROKER.is_dir():
        pdfs.extend(sorted(BROKER.glob("broker_*.pdf")))
    return pdfs


def _has_ground_truth_tables(pdf: Path) -> bool:
    if pdf.name in TABLE_BEARING_NAMES:
        return True
    if pdf.name in BLANK_NAMES:
        return False
    gt = pdf.with_suffix(".json")
    if not gt.is_file():
        return False
    try:
        data = json.loads(gt.read_text(encoding="utf-8"))
    except Exception:
        return False
    tables = data.get("tables") or []
    return len(tables) > 0


def evaluate_one(
    pdf: Path,
    *,
    profile: str,
    out_root: Path,
) -> dict[str, Any]:
    from finreportparser.config import load_config
    from finreportparser.fusion.table_quality import score_table
    from finreportparser.pipeline.orchestrator import parse_pdf
    from finreportparser.types import BlockType

    odir = out_root / profile / pdf.stem
    odir.mkdir(parents=True, exist_ok=True)
    entry: dict[str, Any] = {
        "pdf": pdf.name,
        "path": str(pdf.relative_to(REPO_ROOT)) if pdf.is_relative_to(REPO_ROOT) else str(pdf),
        "profile": profile,
        "ok": False,
        "crash": False,
        "pages": 0,
        "n_tables": 0,
        "n_charts": 0,
        "chars": 0,
        "mean_table_score": 0.0,
        "max_table_score": 0.0,
        "table_headers": [],
        "expects_tables": _has_ground_truth_tables(pdf),
        "blank": pdf.name in BLANK_NAMES,
        "elapsed_s": None,
        "error": "",
    }
    t0 = time.monotonic()
    try:
        cfg = load_config(
            overrides={
                "profile": profile,
                "resume": False,
                "out_dir": str(odir),
                "cache_dir": str(odir / ".cache"),
            }
        )
        doc = parse_pdf(pdf, cfg, out_dir=odir, resume=False)
        tables = [b.text or "" for p in doc.pages for b in p.blocks if b.type == BlockType.TABLE and b.text]
        scores = [score_table(t) for t in tables]
        n_charts = sum(1 for p in doc.pages for b in p.blocks if b.type == BlockType.CHART)
        chars = sum(len(b.text or "") for p in doc.pages for b in p.blocks)
        headers = []
        for t in tables[:5]:
            line = next((ln for ln in t.splitlines() if ln.strip().startswith("|") and "---" not in ln), "")
            if line:
                headers.append(line[:120])
        entry.update(
            {
                "ok": True,
                "pages": len(doc.pages),
                "n_tables": len(tables),
                "n_charts": n_charts,
                "chars": chars,
                "mean_table_score": round(sum(scores) / len(scores), 4) if scores else 0.0,
                "max_table_score": round(max(scores), 4) if scores else 0.0,
                "table_headers": headers,
                "elapsed_s": round(time.monotonic() - t0, 3),
            }
        )
        # Vertical pass criteria
        if entry["blank"]:
            entry["vertical_pass"] = entry["pages"] >= 1 and not entry["crash"]
        elif entry["expects_tables"]:
            entry["vertical_pass"] = entry["n_tables"] >= 1 and entry["chars"] > 0
        else:
            entry["vertical_pass"] = entry["pages"] >= 1 and entry["chars"] > 0
    except Exception as e:
        entry["crash"] = True
        entry["ok"] = False
        entry["vertical_pass"] = False
        entry["error"] = f"{type(e).__name__}: {e}"
        entry["traceback"] = traceback.format_exc()[-2000:]
        entry["elapsed_s"] = round(time.monotonic() - t0, 3)
    return entry


def run_eval(
    *,
    profiles: list[str],
    out_dir: Path,
) -> dict[str, Any]:
    pdfs = _discover_pdfs()
    results: list[dict[str, Any]] = []
    for profile in profiles:
        for pdf in pdfs:
            row = evaluate_one(pdf, profile=profile, out_root=out_dir)
            results.append(row)
            status = "PASS" if row.get("vertical_pass") else ("CRASH" if row.get("crash") else "FAIL")
            print(
                f"{status:5} {profile:9} {pdf.name:28} "
                f"p={row.get('pages')} t={row.get('n_tables')} "
                f"chars={row.get('chars')} sc={row.get('mean_table_score')} "
                f"{row.get('error', '')[:80]}",
                flush=True,
            )

    crashes = [r for r in results if r.get("crash")]
    fails = [r for r in results if not r.get("vertical_pass")]
    summary = {
        "total": len(results),
        "profiles": profiles,
        "pdf_count": len(pdfs),
        "vertical_pass": len(results) - len(fails),
        "vertical_fail": len(fails),
        "crashes": len(crashes),
        "fail_names": [f"{r['profile']}:{r['pdf']}" for r in fails],
        "good_means": (
            "Chinese digital/broker fixtures under lite/balanced complete without crash; "
            "table-bearing PDFs yield ≥1 TABLE with non-empty text; blank fixture may have 0 tables."
        ),
    }
    report = {
        "schema": "finreportparser.vertical_eval.v1",
        "results": results,
        "summary": summary,
    }
    return report


def write_summary_md(report: dict[str, Any], path: Path) -> None:
    s = report["summary"]
    lines = [
        "# Vertical evaluation summary",
        "",
        f"- Profiles: `{', '.join(s['profiles'])}`",
        f"- Runs: {s['total']} (pdfs × profiles)",
        f"- Vertical pass: **{s['vertical_pass']}/{s['total']}**",
        f"- Crashes: **{s['crashes']}**",
        "",
        "## What “good” means (this vertical)",
        "",
        s["good_means"],
        "",
        "## Per-PDF",
        "",
        "| profile | pdf | pass | pages | tables | mean_score | chars |",
        "|---------|-----|------|------:|-------:|-----------:|------:|",
    ]
    for r in report["results"]:
        lines.append(
            f"| {r['profile']} | {r['pdf']} | {r.get('vertical_pass')} | "
            f"{r.get('pages')} | {r.get('n_tables')} | {r.get('mean_table_score')} | {r.get('chars')} |"
        )
    if s["fail_names"]:
        lines.extend(["", "## Failures", ""])
        for name in s["fail_names"]:
            lines.append(f"- `{name}`")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Vertical Chinese financial PDF eval harness")
    parser.add_argument(
        "--profiles",
        default="lite,balanced",
        help="Comma-separated profiles (default: lite,balanced)",
    )
    parser.add_argument(
        "--out",
        default=str(REPO_ROOT / "output" / "vertical_eval"),
        help="Output directory for metrics + parse artifacts",
    )
    args = parser.parse_args(argv)
    profiles = [p.strip() for p in args.profiles.split(",") if p.strip()]
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Ensure package import path when run as script without install
    src = REPO_ROOT / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))

    report = run_eval(profiles=profiles, out_dir=out_dir)
    metrics_path = out_dir / "vertical_metrics.json"
    metrics_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_summary_md(report, out_dir / "vertical_summary.md")
    print(f"\nWrote {metrics_path}", flush=True)
    print(f"Wrote {out_dir / 'vertical_summary.md'}", flush=True)
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2), flush=True)

    if report["summary"]["crashes"] > 0 or report["summary"]["vertical_fail"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

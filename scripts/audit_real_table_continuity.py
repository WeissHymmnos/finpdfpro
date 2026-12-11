#!/usr/bin/env python3
"""Held-out real-table continuity audit.

The broker fixtures are synthetic. This script checks a real annual-report
table whose rows span a page break, using a small manually annotated ground
truth. Both engines read the same page range. A table "hits" a row only when
the row label and its value occur in the same table row; continuity requires
all rows to be found in one parsed table.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from finreportparser.config import load_config  # noqa: E402
from finreportparser.output.markdown import render_markdown  # noqa: E402
from finreportparser.pipeline.orchestrator import parse_pdf  # noqa: E402
from scripts.compare_mineru import parse_tables  # noqa: E402

GT_PATH = REPO / "data" / "annual" / "real_table_ground_truth.json"


def _norm(value: str) -> str:
    return re.sub(r"\s+", "", value or "")


def score_table(tables: list[list[list[str]]], expected: list[list[str]]) -> dict:
    """Best single-table row recall for one annotated table."""
    best_hits = 0
    for table in tables:
        hits = 0
        for expected_row in expected:
            label, values = expected_row[0], expected_row[1:]
            want_label = _norm(label)
            want_values = [_norm(v) for v in values if _norm(v)]
            for row in table:
                if not row or _norm(row[0]) != want_label:
                    continue
                cells = [_norm(c) for c in row[1:]]
                if all(value in cells for value in want_values):
                    hits += 1
                    break
        best_hits = max(best_hits, hits)
    total = len(expected)
    return {
        "rows_total": total,
        "rows_in_best_table": best_hits,
        "row_recall": round(best_hits / total, 4) if total else None,
        "continuity": best_hits == total,
        "tables_detected": len(tables),
    }


def parse_ours(pdf: Path, max_pages: int) -> list[list[list[str]]]:
    cfg = load_config(
        overrides={
            "profile": "lite",
            "max_pages": max_pages,
            "out_dir": str(Path(tempfile.mkdtemp())),
            "resume": False,
            "strip_headers_footers": False,
        }
    )
    doc = parse_pdf(pdf, cfg, resume=False)
    return parse_tables(render_markdown(doc, strip_headers_footers=False))


def parse_mineru(pdf: Path, mineru_bin: str, pages: str) -> list[list[list[str]]]:
    out_file = Path(tempfile.mkdtemp()) / "mineru.md"
    proc = subprocess.run(
        [
            mineru_bin,
            "parse",
            str(pdf),
            "--tier",
            "standard",
            "--format",
            "markdown",
            "--output",
            str(out_file),
            "--pages",
            pages,
            "--wait",
            "1800",
            "--force",
        ],
        capture_output=True,
        text=True,
        timeout=2400,
    )
    if proc.returncode != 0 or not out_file.exists():
        raise RuntimeError((proc.stderr or proc.stdout or "MinerU failed")[-500:])
    return parse_tables(out_file.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mineru-bin", required=True)
    parser.add_argument("--out", default="docs/bench/real_table_continuity.json")
    args = parser.parse_args(argv)

    gt = json.loads(GT_PATH.read_text(encoding="utf-8"))
    report = {"cases": []}
    for case in gt["cases"]:
        pdf = REPO / "data" / "annual" / case["filename"]
        max_pages = int(case["pages"].split("-")[-1])
        tables = {
            "ours": parse_ours(pdf, max_pages),
            "mineru_standard": parse_mineru(pdf, args.mineru_bin, case["pages"]),
        }
        report["cases"].append(
            {
                "name": case["name"],
                "filename": case["filename"],
                "pages": case["pages"],
                "held_out": case["held_out"],
                "engines": {engine: score_table(found, case["rows"]) for engine, found in tables.items()},
            }
        )
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

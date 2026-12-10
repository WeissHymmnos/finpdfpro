#!/usr/bin/env python3
"""Fair FinReportParser vs MinerU comparison on the same PDFs/pages.

Ground truth lives in ``tests/fixtures/broker/*.json`` (tables/metrics) and
``data/annual/ground_truth.json`` (metrics). Both parsers read the same PDF
pages; no page ranges, prompts, or values are altered per parser.

MinerU must be installed separately (``uv pip install mineru``), its models
downloaded (``mineru-models-download --tier standard``), and its local server
running (``mineru server start``). This script invokes the CLI but never
modifies MinerU's output.

Usage:
  uv run python scripts/compare_mineru.py --mineru-bin /tmp/mineru-venv/bin/mineru
  uv run python scripts/compare_mineru.py --mineru-bin ... --tiers flash,standard
"""

from __future__ import annotations

import argparse
import json
import random
import re
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pymupdf as fitz

from finreportparser.config import load_config
from finreportparser.output.markdown import render_markdown
from finreportparser.pipeline.orchestrator import parse_pdf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.audit_text_recall import text_tokens

REPO = Path(__file__).resolve().parent.parent
BROKER_DIR = REPO / "tests" / "fixtures" / "broker"
ANNUAL_DIR = REPO / "data" / "annual"
ANNUAL_GT = ANNUAL_DIR / "ground_truth.json"
ANNUAL_PAGES = "1-15"
ANNUAL_MAX_PAGES = 15


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def _value_forms(value: object) -> set[str]:
    forms: set[str] = set()
    if isinstance(value, (int, float)):
        number = float(value)
        forms.add(str(int(number)) if number.is_integer() else str(value))
        try:
            forms.add(f"{number:,.0f}" if number.is_integer() else f"{number:,.2f}")
        except (ValueError, OverflowError):
            pass
    return forms


def metric_recall(markdown: str, metrics: list[dict]) -> tuple[int, int, list[str]]:
    """Count ground-truth metrics whose name+value appear near each other."""
    rendered = _norm(markdown)
    hits = 0
    missing: list[str] = []
    aliases = {
        "营业收入": ["营业收入", "营收"],
        "营收": ["营收", "营业收入"],
        "归母净利润": ["归母净利润", "净利润", "归属于上市公司股东的净利润"],
        "净利润": ["净利润", "归母净利润", "归属于上市公司股东的净利润"],
        "总资产": ["总资产", "资产总额"],
        "资产总额": ["资产总额", "总资产"],
    }
    for metric in metrics:
        raw_names = [metric.get("raw_name"), metric.get("name")]
        names: list[str] = []
        for name in raw_names:
            if not name:
                continue
            names.extend(aliases.get(str(name), [str(name)]))
        values = _value_forms(metric.get("value"))
        found = False
        for name in names:
            if not name:
                continue
            for match in re.finditer(re.escape(_norm(name)), rendered):
                window = rendered[match.end() : match.end() + 150]
                if any(value in window for value in values):
                    found = True
                    break
            if found:
                break
        if found:
            hits += 1
        else:
            missing.append(str(metric.get("name")))
    return hits, len(metrics), missing


def parse_tables(markdown: str) -> list[list[list[str]]]:
    """Group contiguous pipe rows into tables (GFM or MinerU pipe output)."""
    tables: list[list[list[str]]] = []
    current: list[list[str]] = []

    def _flush() -> None:
        nonlocal current
        if len(current) >= 2:
            tables.append(current)
        current = []

    for line in markdown.splitlines():
        stripped = line.strip()
        if "|" not in stripped:
            _flush()
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if not any(cells):
            _flush()
            continue
        if all(re.fullmatch(r":?-+:?", c or "") for c in cells):
            continue
        current.append(cells)
    _flush()
    return tables


def table_scores(markdown: str, truth_tables: list[dict], cross_page: list[dict] | None = None) -> dict:
    detected = parse_tables(markdown)
    scores: list[float] = []
    for truth in truth_tables:
        header = [_norm(c) for c in truth.get("header", [])]
        best = 0.0
        for table in detected:
            table_header = [_norm(c) for c in table[0]]
            header_hits = sum(1 for want in header if any(want in got or got in want for got in table_header if got))
            header_recall = header_hits / max(1, len(header))
            rows = len(table) - 1
            cols = max(len(row) for row in table)
            # A merged cross-page table contains all per-page rows; accepting
            # rows >= truth rows is fair to both parsers.
            shape_ok = rows >= int(truth.get("rows", 0)) - 1 and abs(cols - int(truth.get("cols", 0))) <= 1
            shape = 1.0 if shape_ok else (0.5 if header_recall >= 0.5 else 0.0)
            best = max(best, 0.6 * header_recall + 0.4 * shape)
        scores.append(best)
    cross_ok = None
    if cross_page:
        cross_ok = 0
        for truth in cross_page:
            header = [_norm(c) for c in truth.get("header", [])]
            total_rows = int(truth.get("total_rows", 0))
            for table in detected:
                table_header = [_norm(c) for c in table[0]]
                header_hits = sum(
                    1 for want in header if any(want in got or got in want for got in table_header if got)
                )
                if header_hits / max(1, len(header)) >= 0.75 and len(table) - 1 >= total_rows - 1:
                    cross_ok = 1
                    break
    return {
        "table_structure": round(sum(scores) / len(scores), 4) if scores else None,
        "tables_detected": len(detected),
        "cross_page_merge": cross_ok,
    }


def text_recall(pdf: Path, markdown: str, max_pages: int | None = None) -> dict:
    """Character-level CJK recall + alphanumeric token recall.

    Reflowed output (MinerU) changes CJK run boundaries, so whole-run token
    matching under-reports it. CJK characters + alnum tokens are fair to both.
    """
    with fitz.open(str(pdf)) as doc:
        selected = list(doc)[:max_pages] if max_pages else list(doc)
        raw = "".join(page.get_text() for page in selected)
        pages = len(selected)
    rendered = _norm(markdown)
    raw_cjk = {ch for ch in raw if "\u4e00" <= ch <= "\u9fff"}
    out_cjk = {ch for ch in rendered if "\u4e00" <= ch <= "\u9fff"}
    cjk_hits = len(raw_cjk & out_cjk)
    cjk_recall = cjk_hits / max(1, len(raw_cjk))
    expected_tokens = {tok for tok in text_tokens(raw) if re.search(r"[A-Za-z0-9]", tok)}
    token_hits = sum(1 for tok in expected_tokens if _norm(tok) in rendered)
    token_recall = token_hits / max(1, len(expected_tokens))
    combined = (cjk_hits + token_hits) / max(1, len(raw_cjk) + len(expected_tokens))
    return {
        "pages": pages,
        "cjk_chars": len(raw_cjk),
        "cjk_recall": round(cjk_recall, 4),
        "alnum_tokens": len(expected_tokens),
        "token_recall": round(token_recall, 4),
        "text_recall": round(combined, 4),
    }


def run_ours(pdf: Path, profile: str, max_pages: int | None, out_dir: Path) -> dict:
    overrides: dict = {
        "profile": profile,
        "out_dir": str(out_dir),
        "cache_dir": str(out_dir / ".cache"),
        "resume": False,
        # Keep headers/footers for the extraction-completeness comparison;
        # MinerU also emits them. Product default (strip=True) is unchanged.
        "strip_headers_footers": False,
    }
    if max_pages:
        overrides["max_pages"] = max_pages
    config = load_config(overrides=overrides)
    started = time.perf_counter()
    doc = parse_pdf(pdf, config, out_dir=out_dir, resume=False)
    markdown = render_markdown(doc, strip_headers_footers=False)
    return {"markdown": markdown, "seconds": round(time.perf_counter() - started, 3)}


def run_mineru(pdf: Path, mineru_bin: str, tier: str, pages: str | None, out_dir: Path) -> dict:
    out_file = out_dir / f"{pdf.stem}_{tier}.md"
    cmd = [
        mineru_bin,
        "parse",
        str(pdf),
        "--tier",
        tier,
        "--format",
        "markdown",
        "--output",
        str(out_file),
        "--wait",
        "1800",
        "--force",
    ]
    if pages:
        cmd += ["--pages", pages]
    started = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=2400)
    elapsed = round(time.perf_counter() - started, 3)
    if proc.returncode != 0 or not out_file.exists():
        return {"error": (proc.stderr or proc.stdout or "mineru failed")[-500:], "seconds": elapsed}
    return {"markdown": out_file.read_text(encoding="utf-8"), "seconds": elapsed}


def evaluate(name: str, pdf: Path, markdown: str, truth: dict, seconds: float, max_pages: int | None = None) -> dict:
    result = {"name": name, "seconds": seconds, **text_recall(pdf, markdown, max_pages)}
    hit, total, missing = metric_recall(markdown, truth.get("metrics", []))
    result.update({"metrics_hit": hit, "metrics_total": total, "metric_missing": missing})
    table_truth = truth.get("tables", [])
    result["tables_detected"] = len(parse_tables(markdown))
    if table_truth:
        result.update(table_scores(markdown, table_truth, truth.get("cross_page_tables")))
    return result


def _aggregate(rows: list[dict]) -> dict:
    if not rows:
        return {}
    metrics_hit = sum(r["metrics_hit"] for r in rows)
    metrics_total = sum(r["metrics_total"] for r in rows)
    structures = [r["table_structure"] for r in rows if r.get("table_structure") is not None]
    cross = [r["cross_page_merge"] for r in rows if r.get("cross_page_merge") is not None]
    return {
        "files": len(rows),
        "text_recall_mean": round(statistics.mean(r["text_recall"] for r in rows), 4),
        "metric_recall": round(metrics_hit / metrics_total, 4) if metrics_total else None,
        "metrics": f"{metrics_hit}/{metrics_total}" if metrics_total else "n/a",
        "tables_detected_mean": round(statistics.mean(r.get("tables_detected", 0) for r in rows), 2),
        "table_structure_mean": round(statistics.mean(structures), 4) if structures else None,
        "cross_page_merge": f"{sum(cross)}/{len(cross)}" if cross else None,
        "table_composite": (
            round(
                (statistics.mean(structures) + (sum(cross) / len(cross) if cross else statistics.mean(structures))) / 2,
                4,
            )
            if structures
            else None
        ),
        "seconds_total": round(sum(r["seconds"] for r in rows), 3),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mineru-bin", required=True, help="Path to the mineru CLI")
    parser.add_argument("--tiers", default="flash,standard", help="Comma-separated MinerU tiers")
    parser.add_argument("--profile", default="lite", choices=["lite", "balanced", "quality"])
    parser.add_argument("--out", default="docs/bench/mineru_comparison.json")
    parser.add_argument("--real-dir", default="", help="Optional real-PDF directory for a text/speed sanity subset")
    parser.add_argument("--real-limit", type=int, default=0)
    parser.add_argument("--real-pages", default="1-10")
    args = parser.parse_args(argv)

    tiers = [tier.strip() for tier in args.tiers.split(",") if tier.strip()]
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    work_root = Path(tempfile.mkdtemp(prefix="frp-vs-mineru-"))

    corpora: dict[str, list[tuple[Path, dict, str | None, int | None]]] = {
        "broker": [
            (pdf, json.loads(pdf.with_suffix(".json").read_text(encoding="utf-8")), None, None)
            for pdf in sorted(BROKER_DIR.glob("*.pdf"))
        ],
        "annual": [],
    }
    if ANNUAL_GT.is_file():
        annual_truth = json.loads(ANNUAL_GT.read_text(encoding="utf-8"))
        for item in annual_truth["pdfs"]:
            pdf = ANNUAL_DIR / item["filename"]
            if pdf.is_file():
                corpora["annual"].append((pdf, item, ANNUAL_PAGES, ANNUAL_MAX_PAGES))

    if args.real_dir and args.real_limit > 0:
        real_dir = Path(args.real_dir).expanduser()
        real_pdfs = [
            pdf
            for pdf in sorted(real_dir.rglob("*.pdf"))
            if pdf.is_file() and not pdf.name.startswith(".") and pdf.stat().st_size > 0
        ]
        random.seed(42)
        picked = random.sample(real_pdfs, min(args.real_limit, len(real_pdfs)))
        real_max = (
            int(args.real_pages.split("-")[0]) if "-" not in args.real_pages else int(args.real_pages.split("-")[1])
        )
        corpora["real"] = [(pdf, {}, args.real_pages, real_max) for pdf in picked]

    report: dict = {"ours_profile": args.profile, "mineru_tiers": tiers, "corpora": {}}
    for corpus_name, items in corpora.items():
        if not items:
            continue
        engines = ["ours", *tiers]
        results: dict[str, list[dict]] = {engine: [] for engine in engines}
        for index, (pdf, truth, pages, max_pages) in enumerate(items):
            ours = run_ours(pdf, args.profile, max_pages, work_root / f"{corpus_name}-{index}-ours")
            results["ours"].append(evaluate(pdf.name, pdf, ours["markdown"], truth, ours["seconds"], max_pages))
            for tier in tiers:
                mineru = run_mineru(pdf, args.mineru_bin, tier, pages, work_root / f"{corpus_name}-{index}-{tier}")
                if "error" in mineru:
                    results[tier].append({"name": pdf.name, "error": mineru["error"], "seconds": mineru["seconds"]})
                    continue
                results[tier].append(evaluate(pdf.name, pdf, mineru["markdown"], truth, mineru["seconds"], max_pages))

        corpus_report: dict = {}
        for engine, rows in results.items():
            ok_rows = [row for row in rows if "error" not in row]
            corpus_report[engine] = {"aggregate": _aggregate(ok_rows), "files": rows}
        report["corpora"][corpus_name] = corpus_report

    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

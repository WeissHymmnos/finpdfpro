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
import hashlib
import html
import json
import platform
import random
import re
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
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


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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


_HTML_TABLE_RE = re.compile(r"<table\b.*?</table>", re.I | re.S)
_HTML_ROW_RE = re.compile(r"<tr\b.*?</tr>", re.I | re.S)
_HTML_CELL_RE = re.compile(r"<t[dh]\b([^>]*)>(.*?)</t[dh]>", re.I | re.S)
_COLSPAN_RE = re.compile(r"colspan\s*=\s*[\"']?(\d+)", re.I)


def _html_tables(markdown: str) -> list[list[list[str]]]:
    tables: list[list[list[str]]] = []
    for table_html in _HTML_TABLE_RE.findall(markdown):
        rows: list[list[str]] = []
        for row_html in _HTML_ROW_RE.findall(table_html):
            cells: list[str] = []
            for attrs, raw in _HTML_CELL_RE.findall(row_html):
                text = html.unescape(re.sub(r"<[^>]+>", "", raw)).strip()
                span_match = _COLSPAN_RE.search(attrs)
                span = int(span_match.group(1)) if span_match else 1
                cells.extend([text] + [""] * (span - 1))
            if cells:
                rows.append(cells)
        if rows:
            tables.append(rows)
    return tables


def parse_tables(markdown: str) -> list[list[list[str]]]:
    """Parse GFM pipe tables and MinerU's HTML tables into cell rows."""
    tables: list[list[list[str]]] = _html_tables(markdown)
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
    cross_truth = truth.get("cross_page_tables", [])
    result["tables_detected"] = len(parse_tables(markdown))
    result["table_truth_count"] = len(table_truth)
    result["cross_truth_count"] = len(cross_truth)
    if table_truth:
        result.update(table_scores(markdown, table_truth, cross_truth))
    return result


def _aggregate(rows: list[dict]) -> dict:
    if not rows:
        return {}
    metrics_hit = sum(r.get("metrics_hit", 0) for r in rows)
    metrics_total = sum(r.get("metrics_total", 0) for r in rows)
    structures = [(r.get("table_structure") or 0.0) for r in rows if r.get("table_truth_count", 0)]
    cross = [(r.get("cross_page_merge") or 0) for r in rows if r.get("cross_truth_count", 0)]
    table_weight = sum(r.get("table_truth_count", 0) for r in rows)
    cross_weight = sum(r.get("cross_truth_count", 0) for r in rows)
    weighted = None
    if table_weight + cross_weight:
        structure_sum = sum((r.get("table_structure") or 0.0) * r.get("table_truth_count", 0) for r in rows)
        cross_sum = sum((r.get("cross_page_merge") or 0) * r.get("cross_truth_count", 0) for r in rows)
        weighted = round((structure_sum + cross_sum) / (table_weight + cross_weight), 4)
    return {
        "files": len(rows),
        "errors": sum(1 for r in rows if "error" in r),
        "text_recall_mean": round(statistics.mean(r.get("text_recall", 0.0) for r in rows), 4),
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
        "table_composite_weighted": weighted,
        "seconds_total": round(sum(r.get("seconds", 0.0) for r in rows), 3),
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
    parser.add_argument("--real-only", action="store_true", help="Skip broker/annual corpora")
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
    if args.real_only:
        corpora["broker"] = []
    if ANNUAL_GT.is_file() and not args.real_only:
        annual_truth = json.loads(ANNUAL_GT.read_text(encoding="utf-8"))
        for item in annual_truth["pdfs"]:
            pdf = ANNUAL_DIR / item["filename"]
            if pdf.is_file():
                corpora["annual"].append((pdf, item, ANNUAL_PAGES, ANNUAL_MAX_PAGES))

    if args.real_dir and args.real_limit > 0:
        real_dir = Path(args.real_dir).expanduser()
        if "-" in args.real_pages:
            start_s, end_s = args.real_pages.split("-", 1)
            if int(start_s) != 1:
                raise SystemExit("--real-pages must start at 1 for a symmetric page range")
            real_max = int(end_s) - int(start_s) + 1
        else:
            real_max = int(args.real_pages)
        seen_hashes: set[str] = set()
        real_pdfs: list[Path] = []
        for pdf in sorted(real_dir.rglob("*.pdf")):
            if not pdf.is_file() or pdf.name.startswith(".") or pdf.stat().st_size <= 0:
                continue
            digest = _sha256(pdf)
            if digest in seen_hashes:
                continue
            seen_hashes.add(digest)
            real_pdfs.append(pdf)
        random.seed(42)
        picked = random.sample(real_pdfs, min(args.real_limit, len(real_pdfs)))
        corpora["real"] = [(pdf, {}, args.real_pages, real_max) for pdf in picked]

    try:
        mineru_version = subprocess.run(
            [args.mineru_bin, "--version"], capture_output=True, text=True, timeout=30
        ).stdout.strip()
    except Exception:  # pragma: no cover - best-effort provenance
        mineru_version = ""
    try:
        git_sha = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True, timeout=30
        ).stdout.strip()
        git_status = subprocess.run(
            ["git", "status", "--porcelain"], cwd=REPO, capture_output=True, text=True, timeout=30
        ).stdout.strip()
    except Exception:  # pragma: no cover - best-effort provenance
        git_sha = ""
        git_status = ""
    report: dict = {
        "meta": {
            "started_at": datetime.now(UTC).isoformat(),
            "git_sha": git_sha,
            "git_status": git_status,
            "script_sha256": _sha256(Path(__file__).resolve()),
            "ours_profile": args.profile,
            "ours_header_footers": "kept (strip_headers_footers=False, benchmark mode)",
            "mineru_bin": args.mineru_bin,
            "mineru_version": mineru_version,
            "mineru_tiers": tiers,
            "seed": 42,
            "argv": sys.argv,
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "processor": platform.processor(),
        },
        "ours_profile": args.profile,
        "mineru_tiers": tiers,
        "corpora": {},
    }
    for corpus_name, items in corpora.items():
        if not items:
            continue
        engines = ["ours", *tiers]
        results: dict[str, list[dict]] = {engine: [] for engine in engines}
        for index, (pdf, truth, pages, max_pages) in enumerate(items):
            ours = run_ours(pdf, args.profile, max_pages, work_root / f"{corpus_name}-{index}-ours")
            ours_row = evaluate(pdf.name, pdf, ours["markdown"], truth, ours["seconds"], max_pages)
            ours_row["pdf_sha256"] = _sha256(pdf)
            results["ours"].append(ours_row)
            for tier in tiers:
                mineru = run_mineru(pdf, args.mineru_bin, tier, pages, work_root / f"{corpus_name}-{index}-{tier}")
                if "error" in mineru:
                    results[tier].append(
                        {
                            "name": pdf.name,
                            "error": mineru["error"],
                            "seconds": mineru["seconds"],
                            "text_recall": 0.0,
                            "metrics_hit": 0,
                            "metrics_total": len(truth.get("metrics", [])),
                            "tables_detected": 0,
                            "table_truth_count": len(truth.get("tables", [])),
                            "cross_truth_count": len(truth.get("cross_page_tables", [])),
                            "pdf_sha256": _sha256(pdf),
                        }
                    )
                    continue
                mineru_row = evaluate(pdf.name, pdf, mineru["markdown"], truth, mineru["seconds"], max_pages)
                mineru_row["pdf_sha256"] = _sha256(pdf)
                results[tier].append(mineru_row)

        corpus_report: dict = {}
        for engine, rows in results.items():
            corpus_report[engine] = {"aggregate": _aggregate(rows), "files": rows}
        report["corpora"][corpus_name] = corpus_report

    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

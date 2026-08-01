#!/usr/bin/env python3
"""Generate a large digital PDF eval corpus (Chinese + English financial-style).

Produces deterministic one-page digital PDFs with embedded pipe/word-box tables
so the shipped text-layer table path can recover them under ``lite``.

Usage::

    uv run python scripts/generate_eval_corpus.py --out data/eval_corpus --zh 200 --en 200

Writes ``manifest.json`` under *out* with language labels and expects_table flags.
Large binaries should stay gitignored; regenerate on demand.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import fitz

REPO = Path(__file__).resolve().parent.parent

# Sample metric rows for Chinese digital reports
_ZH_METRICS = [
    ("营业收入", "80.0亿元", "100.0亿元"),
    ("归母净利润", "10.0亿元", "12.3亿元"),
    ("毛利率", "28.5%", "30.1%"),
    ("ROE", "12.0%", "14.5%"),
    ("总资产", "500.0亿元", "560.0亿元"),
    ("经营活动现金流", "15.2亿元", "18.0亿元"),
]

_EN_METRICS = [
    ("Revenue", "80.0", "100.0"),
    ("Net Income", "10.0", "12.3"),
    ("Gross Margin", "28.5%", "30.1%"),
    ("ROE", "12.0%", "14.5%"),
    ("Total Assets", "500.0", "560.0"),
    ("Operating Cash Flow", "15.2", "18.0"),
]


def _write_zh_pdf(path: Path, idx: int) -> None:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    font = fitz.Font("cjk")
    page.insert_font(fontname="cjk", fontbuffer=font.buffer)
    title = f"【评测样例】财务摘要报告第{idx:04d}号"
    page.insert_text((50, 50), title, fontname="cjk", fontsize=14)
    page.insert_text(
        (50, 75),
        f"2025年度，公司实现营业收入100.0亿元，归母净利润12.3亿元，样本编号{idx:04d}。",
        fontname="cjk",
        fontsize=11,
    )
    # Multi-column table via positioned text (word-box extractable)
    headers = ["财务指标", "2024年", "2025年"]
    y = 120
    for i, h in enumerate(headers):
        page.insert_text((50 + i * 140, y), h, fontname="cjk", fontsize=11)
    rows = _ZH_METRICS[: 3 + (idx % 4)]
    for r_i, row in enumerate(rows):
        yy = y + 22 + r_i * 20
        for c_i, cell in enumerate(row):
            page.insert_text((50 + c_i * 140, yy), cell, fontname="cjk", fontsize=11)
    # Also embed a pipe-style line block for pipe fallback
    pipe_y = y + 22 + len(rows) * 20 + 40
    page.insert_text((50, pipe_y), "指标 | 数值 | 单位", fontname="cjk", fontsize=10)
    page.insert_text((50, pipe_y + 18), f"样本号 | {idx:04d} | 编号", fontname="cjk", fontsize=10)
    page.insert_text((50, pipe_y + 36), "营收增速 | 15.2 | %", fontname="cjk", fontsize=10)
    doc.save(path)
    doc.close()


def _write_en_pdf(path: Path, idx: int) -> None:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    title = f"Eval Sample Financial Summary No. {idx:04d}"
    page.insert_text((50, 50), title, fontsize=14)
    page.insert_text(
        (50, 75),
        f"In FY2025 the company reported revenue of 100.0 and net income of 12.3. Sample {idx:04d}.",
        fontsize=11,
    )
    headers = ["Metric", "2024", "2025"]
    y = 120
    for i, h in enumerate(headers):
        page.insert_text((50 + i * 140, y), h, fontsize=11)
    rows = _EN_METRICS[: 3 + (idx % 4)]
    for r_i, row in enumerate(rows):
        yy = y + 22 + r_i * 20
        for c_i, cell in enumerate(row):
            page.insert_text((50 + c_i * 140, yy), cell, fontsize=11)
    pipe_y = y + 22 + len(rows) * 20 + 40
    page.insert_text((50, pipe_y), "Metric | Value | Unit", fontsize=10)
    page.insert_text((50, pipe_y + 18), f"SampleId | {idx:04d} | id", fontsize=10)
    page.insert_text((50, pipe_y + 36), "RevenueGrowth | 15.2 | %", fontsize=10)
    doc.save(path)
    doc.close()


def generate(out: Path, zh: int, en: int) -> dict:
    out = out.resolve()
    zh_dir = out / "zh"
    en_dir = out / "en"
    zh_dir.mkdir(parents=True, exist_ok=True)
    en_dir.mkdir(parents=True, exist_ok=True)

    entries: list[dict] = []
    for i in range(1, zh + 1):
        p = zh_dir / f"zh_fin_{i:04d}.pdf"
        if not p.is_file():
            _write_zh_pdf(p, i)
        entries.append(
            {
                "path": str(p),
                "rel": str(p.relative_to(out)),
                "language": "zh",
                "expects_table": True,
                "blank": False,
                "name": p.name,
            }
        )
    for i in range(1, en + 1):
        p = en_dir / f"en_fin_{i:04d}.pdf"
        if not p.is_file():
            _write_en_pdf(p, i)
        entries.append(
            {
                "path": str(p),
                "rel": str(p.relative_to(out)),
                "language": "en",
                "expects_table": True,
                "blank": False,
                "name": p.name,
            }
        )

    # Include in-repo fixtures as bonus (not required for counts)
    fixtures = REPO / "tests" / "fixtures"
    for pdf in sorted(fixtures.glob("sample_*.pdf")):
        lang = "en" if "english" in pdf.name.lower() else "zh"
        blank = "blank" in pdf.name.lower()
        entries.append(
            {
                "path": str(pdf.resolve()),
                "rel": f"fixtures/{pdf.name}",
                "language": lang,
                "expects_table": pdf.name == "sample_digital.pdf",
                "blank": blank,
                "name": pdf.name,
                "source": "repo_fixture",
            }
        )
    broker = fixtures / "broker"
    if broker.is_dir():
        for pdf in sorted(broker.glob("broker_*.pdf")):
            entries.append(
                {
                    "path": str(pdf.resolve()),
                    "rel": f"fixtures/broker/{pdf.name}",
                    "language": "zh",
                    "expects_table": True,
                    "blank": False,
                    "name": pdf.name,
                    "source": "repo_fixture",
                }
            )

    zh_count = sum(1 for e in entries if e["language"] == "zh" and e.get("source") != "repo_fixture")
    en_count = sum(1 for e in entries if e["language"] == "en" and e.get("source") != "repo_fixture")
    # Also count all labeled
    zh_all = sum(1 for e in entries if e["language"] == "zh")
    en_all = sum(1 for e in entries if e["language"] == "en")

    manifest = {
        "schema": "finreportparser.eval_corpus.v1",
        "out_dir": str(out),
        "zh_generated": zh_count,
        "en_generated": en_count,
        "zh_count": zh_all,
        "en_count": en_all,
        "total": len(entries),
        "entries": entries,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Generate zh/en digital PDF eval corpus")
    p.add_argument("--out", default=str(REPO / "data" / "eval_corpus"))
    p.add_argument("--zh", type=int, default=200)
    p.add_argument("--en", type=int, default=200)
    args = p.parse_args(argv)
    if args.zh < 1 or args.en < 1:
        print("zh/en must be >= 1", file=sys.stderr)
        return 2
    m = generate(Path(args.out), args.zh, args.en)
    print(
        json.dumps(
            {
                "out": m["out_dir"],
                "zh_generated": m["zh_generated"],
                "en_generated": m["en_generated"],
                "zh_count": m["zh_count"],
                "en_count": m["en_count"],
                "total": m["total"],
            },
            indent=2,
        )
    )
    if m["zh_generated"] < args.zh or m["en_generated"] < args.en:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

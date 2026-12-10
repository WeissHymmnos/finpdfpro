#!/usr/bin/env python3
"""Generate a large digital PDF eval corpus (Chinese + English financial-style).

Each PDF is paired with **per-document ground truth** (required tokens + table
expectations) so evaluation can compare parse output **document-by-document**.

Usage::

    uv run python scripts/generate_eval_corpus.py --out data/eval_corpus --zh 200 --en 200
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pymupdf as fitz

REPO = Path(__file__).resolve().parent.parent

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


def _zh_ground_truth(idx: int) -> dict:
    rows = _ZH_METRICS[: 3 + (idx % 4)]
    tokens = [
        f"第{idx:04d}号",
        f"{idx:04d}",
        "财务指标",
        "2024年",
        "2025年",
        "营业收入",
        "100.0",
        "归母净利润",
        "12.3",
    ]
    for name, a, b in rows:
        tokens.extend([name, a.replace("亿元", "").replace("%", ""), b.replace("亿元", "").replace("%", "")])
    # unique preserve order
    seen: set[str] = set()
    req: list[str] = []
    for t in tokens:
        t = t.strip()
        if t and t not in seen:
            seen.add(t)
            req.append(t)
    return {
        "required_tokens": req,
        "must_have_table": True,
        "table_headers": ["财务指标", "2024年", "2025年"],
        "sample_id": f"{idx:04d}",
        "language": "zh",
    }


def _en_ground_truth(idx: int) -> dict:
    rows = _EN_METRICS[: 3 + (idx % 4)]
    tokens = [
        f"No. {idx:04d}",
        f"{idx:04d}",
        "Metric",
        "2024",
        "2025",
        "Revenue",
        "100.0",
        "Net Income",
        "12.3",
    ]
    for name, a, b in rows:
        tokens.extend([name, a.replace("%", ""), b.replace("%", "")])
    seen: set[str] = set()
    req: list[str] = []
    for t in tokens:
        t = t.strip()
        if t and t not in seen:
            seen.add(t)
            req.append(t)
    return {
        "required_tokens": req,
        "must_have_table": True,
        "table_headers": ["Metric", "2024", "2025"],
        "sample_id": f"{idx:04d}",
        "language": "en",
    }


def _write_zh_pdf(path: Path, idx: int) -> dict:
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
    headers = ["财务指标", "2024年", "2025年"]
    y = 120
    for i, h in enumerate(headers):
        page.insert_text((50 + i * 140, y), h, fontname="cjk", fontsize=11)
    rows = _ZH_METRICS[: 3 + (idx % 4)]
    for r_i, row in enumerate(rows):
        yy = y + 22 + r_i * 20
        for c_i, cell in enumerate(row):
            page.insert_text((50 + c_i * 140, yy), cell, fontname="cjk", fontsize=11)
    pipe_y = y + 22 + len(rows) * 20 + 40
    page.insert_text((50, pipe_y), "指标 | 数值 | 单位", fontname="cjk", fontsize=10)
    page.insert_text((50, pipe_y + 18), f"样本号 | {idx:04d} | 编号", fontname="cjk", fontsize=10)
    page.insert_text((50, pipe_y + 36), "营收增速 | 15.2 | %", fontname="cjk", fontsize=10)
    doc.save(path)
    doc.close()
    gt = _zh_ground_truth(idx)
    gt_path = path.with_suffix(".gold.json")
    gt_path.write_text(json.dumps(gt, ensure_ascii=False, indent=2), encoding="utf-8")
    return gt


def _write_en_pdf(path: Path, idx: int) -> dict:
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
    gt = _en_ground_truth(idx)
    gt_path = path.with_suffix(".gold.json")
    gt_path.write_text(json.dumps(gt, ensure_ascii=False, indent=2), encoding="utf-8")
    return gt


def generate(out: Path, zh: int, en: int) -> dict:
    out = out.resolve()
    zh_dir = out / "zh"
    en_dir = out / "en"
    zh_dir.mkdir(parents=True, exist_ok=True)
    en_dir.mkdir(parents=True, exist_ok=True)

    entries: list[dict] = []
    for i in range(1, zh + 1):
        p = zh_dir / f"zh_fin_{i:04d}.pdf"
        gt = _write_zh_pdf(p, i)
        entries.append(
            {
                "path": str(p),
                "gold_path": str(p.with_suffix(".gold.json")),
                "rel": str(p.relative_to(out)),
                "language": "zh",
                "expects_table": True,
                "blank": False,
                "name": p.name,
                "ground_truth": gt,
            }
        )
    for i in range(1, en + 1):
        p = en_dir / f"en_fin_{i:04d}.pdf"
        gt = _write_en_pdf(p, i)
        entries.append(
            {
                "path": str(p),
                "gold_path": str(p.with_suffix(".gold.json")),
                "rel": str(p.relative_to(out)),
                "language": "en",
                "expects_table": True,
                "blank": False,
                "name": p.name,
                "ground_truth": gt,
            }
        )

    # Repo fixtures with hand gold where known
    fixtures = REPO / "tests" / "fixtures"
    digital = fixtures / "sample_digital.pdf"
    if digital.is_file():
        gt = {
            "required_tokens": ["财务指标", "2024年", "2025年", "营业收入", "归母净利润", "100.0", "12.3"],
            "must_have_table": True,
            "table_headers": ["财务指标", "2024年", "2025年"],
            "language": "zh",
        }
        gold_p = out / "fixtures_gold" / "sample_digital.gold.json"
        gold_p.parent.mkdir(parents=True, exist_ok=True)
        gold_p.write_text(json.dumps(gt, ensure_ascii=False, indent=2), encoding="utf-8")
        entries.append(
            {
                "path": str(digital.resolve()),
                "gold_path": str(gold_p),
                "rel": "fixtures/sample_digital.pdf",
                "language": "zh",
                "expects_table": True,
                "blank": False,
                "name": digital.name,
                "ground_truth": gt,
                "source": "repo_fixture",
            }
        )
    blank = fixtures / "sample_blank.pdf"
    if blank.is_file():
        gt = {"required_tokens": [], "must_have_table": False, "language": "zh", "blank": True}
        gold_p = out / "fixtures_gold" / "sample_blank.gold.json"
        gold_p.parent.mkdir(parents=True, exist_ok=True)
        gold_p.write_text(json.dumps(gt, ensure_ascii=False, indent=2), encoding="utf-8")
        entries.append(
            {
                "path": str(blank.resolve()),
                "gold_path": str(gold_p),
                "rel": "fixtures/sample_blank.pdf",
                "language": "zh",
                "expects_table": False,
                "blank": True,
                "name": blank.name,
                "ground_truth": gt,
                "source": "repo_fixture",
            }
        )
    english = fixtures / "sample_english.pdf"
    if english.is_file():
        # text-only sample: require some non-empty content tokens if known; else any chars
        gt = {
            "required_tokens": [],  # no fixed tokens; non-blank content gate only
            "must_have_table": False,
            "language": "en",
            "require_nonempty": True,
        }
        gold_p = out / "fixtures_gold" / "sample_english.gold.json"
        gold_p.parent.mkdir(parents=True, exist_ok=True)
        gold_p.write_text(json.dumps(gt, ensure_ascii=False, indent=2), encoding="utf-8")
        entries.append(
            {
                "path": str(english.resolve()),
                "gold_path": str(gold_p),
                "rel": "fixtures/sample_english.pdf",
                "language": "en",
                "expects_table": False,
                "blank": False,
                "name": english.name,
                "ground_truth": gt,
                "source": "repo_fixture",
            }
        )
    broker = fixtures / "broker"
    if broker.is_dir():
        # Per-PDF gold from the text layer so accuracy is document-aligned
        # (not a shared token list that some fixtures never contain).
        _broker_gold: dict[str, dict] = {
            "broker_01": {
                "required_tokens": ["营业收入", "归母净利润", "ROE", "2024年", "2025年", "100.0"],
                "must_have_table": True,
                "language": "zh",
            },
            "broker_02": {
                "required_tokens": ["营业收入", "归母净利润", "ROE", "2025年", "250.0"],
                "must_have_table": True,
                "language": "zh",
            },
            "broker_03": {
                "required_tokens": ["营业收入", "归母净利润", "毛利率", "ROE", "PE"],
                "must_have_table": True,
                "language": "zh",
            },
            "broker_04": {
                # this fixture uses 营收 (not 营业收入) in body + tables
                "required_tokens": ["营收", "归母净利润", "ROE", "DCF", "目标价", "120.0"],
                "must_have_table": True,
                "language": "zh",
            },
            "broker_05": {
                "required_tokens": ["营业收入", "归母净利润", "ROE", "PE", "80.0"],
                "must_have_table": True,
                "language": "zh",
            },
        }
        for pdf in sorted(broker.glob("broker_*.pdf")):
            gt = dict(
                _broker_gold.get(
                    pdf.stem,
                    {
                        "required_tokens": ["归母"],
                        "must_have_table": True,
                        "language": "zh",
                    },
                )
            )
            gold_p = out / "fixtures_gold" / f"{pdf.stem}.gold.json"
            gold_p.parent.mkdir(parents=True, exist_ok=True)
            gold_p.write_text(json.dumps(gt, ensure_ascii=False, indent=2), encoding="utf-8")
            entries.append(
                {
                    "path": str(pdf.resolve()),
                    "gold_path": str(gold_p),
                    "rel": f"fixtures/broker/{pdf.name}",
                    "language": "zh",
                    "expects_table": True,
                    "blank": False,
                    "name": pdf.name,
                    "ground_truth": gt,
                    "source": "repo_fixture",
                }
            )

    zh_g = sum(1 for e in entries if e["language"] == "zh" and e.get("source") != "repo_fixture")
    en_g = sum(1 for e in entries if e["language"] == "en" and e.get("source") != "repo_fixture")
    zh_all = sum(1 for e in entries if e["language"] == "zh")
    en_all = sum(1 for e in entries if e["language"] == "en")

    manifest = {
        "schema": "finreportparser.eval_corpus.v2",
        "out_dir": str(out),
        "zh_generated": zh_g,
        "en_generated": en_g,
        "zh_count": zh_all,
        "en_count": en_all,
        "total": len(entries),
        "comparison": "per_document_token_match_against_ground_truth",
        "entries": entries,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Generate zh/en digital PDF eval corpus with per-doc gold")
    p.add_argument("--out", default=str(REPO / "data" / "eval_corpus"))
    p.add_argument("--zh", type=int, default=200)
    p.add_argument("--en", type=int, default=200)
    args = p.parse_args(argv)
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
                "comparison": m["comparison"],
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0 if m["zh_generated"] >= args.zh and m["en_generated"] >= args.en else 1


if __name__ == "__main__":
    raise SystemExit(main())

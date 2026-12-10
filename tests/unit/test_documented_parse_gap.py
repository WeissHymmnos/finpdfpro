"""Lock documented parse-quality/speed figures and drive the shipped router.

The gap analysis quotes README / docs/bench numbers and explains digital-vs-scan
speed via ``page_router`` / ``method_select`` / ``PROFILES``. This test reads those
source artifacts and calls the real shipped functions (no reimplementation).
"""

from __future__ import annotations

import json
from pathlib import Path

from finreportparser.pipeline.method_select import page_wants_ocr, select_document_method
from finreportparser.pipeline.page_router import classify_page, route_page
from finreportparser.profiles import PROFILE_ALIASES, PROFILES
from finreportparser.types import (
    BBox,
    BlockType,
    ImageRegion,
    PageBlock,
    PageClass,
    PageResult,
    QualityMode,
)

REPO = Path(__file__).resolve().parents[2]


def _page(*, chars: int = 0, needs_ocr: bool = False, text: str | None = None) -> PageResult:
    if text is None:
        text = ("financial report paragraph with numbers 12.3. " * 20)[:chars] if chars else ""
    blocks = [PageBlock(type=BlockType.TEXT, text=text)] if text else []
    return PageResult(page_num=1, needs_ocr=needs_ocr, blocks=blocks)


def test_stage_summary_documents_512_subset_and_category_holes():
    text = (REPO / "docs/bench/olmocr_bench_stage_summary.md").read_text(encoding="utf-8")
    assert "512 个单元测试" in text
    assert "overall = 54.32%" in text
    assert "**54.32%**" in text
    # per-jsonl (verbatim latest column)
    assert "**11.76%**" in text and "`old_scans.jsonl`" in text
    assert "13.24%" in text  # baseline that 11.76% regressed from
    assert "**63.49%**" in text and "`arxiv_math.jsonl`" in text
    assert "**92.59%**" in text and "`headers_footers.jsonl`" in text
    assert "**58.82%**" in text and "`long_tiny_text.jsonl`" in text
    assert "**64.44%**" in text and "`multi_column.jsonl`" in text
    assert "**36.43%**" in text and "`old_scans_math.jsonl`" in text
    assert "**52.70%**" in text and "`table_tests.jsonl`" in text
    # per-type
    assert "`absent`" in text and "**92.06%**" in text
    assert "`math`" in text and "**45.32%**" in text
    assert "`order`" in text and "**45.45%**" in text
    assert "`present`" in text and "**34.91%**" in text
    assert "`table`" in text and "**52.70%**" in text


def test_readme_profile_speed_ram_and_bench_line():
    text = (REPO / "README.md").read_text(encoding="utf-8")
    assert "**54.32%**" in text
    assert "PyMuPDF 16.57%" in text
    assert "**100%** (407/407)" in text or "**100%**（407/407）" in text
    assert "~140 MB" in text
    assert "~50 ms" in text
    assert "~3 s" in text
    assert "~8 s" in text
    assert "16 GB" in text


def test_large_eval_407_of_407_from_shipped_json():
    metrics = json.loads((REPO / "docs/bench/large_eval_metrics.json").read_text(encoding="utf-8"))
    summary = metrics["summary"]
    assert summary["formula"] == "407/407"
    assert summary["pass"] == 407
    assert summary["total"] == 407
    assert summary["accuracy"] == 1.0
    assert summary["mean_token_recall"] == 1.0
    assert summary["profile"] == "lite"
    md = (REPO / "docs/bench/large_eval_summary.md").read_text(encoding="utf-8")
    assert "407/407" in md
    assert "100%" in md


def test_lite_sample_timing_from_bench_json():
    bench = json.loads((REPO / "docs/bench/bench_summary.json").read_text(encoding="utf-8"))
    lite = next(r for r in bench["results"] if r["profile"] == "lite")
    assert lite["seconds"] == 1.668
    assert lite["peak_rss_mb"] == 132.5
    assert lite["pages"] == 36
    lite_m = json.loads((REPO / "docs/bench/lite_metrics.json").read_text(encoding="utf-8"))
    assert lite_m["seconds"] == 1.713
    assert lite_m["peak_rss_mb"] == 135.8
    assert lite_m["pages"] == 36
    assert lite_m["profile"] == "lite"


def test_lite_profile_disables_ocr_structure_vlm():
    lite = PROFILES["lite"]
    assert lite["allow_ocr"] is False
    assert lite["allow_structure"] is False
    assert lite["allow_vlm"] is False
    assert PROFILE_ALIASES["max_quality"] == "quality"
    quality = PROFILES["quality"]
    assert quality["allow_ocr"] is True
    assert quality["allow_structure"] is True
    assert quality["mode"] == "max-quality"


def test_digital_text_rich_skips_ocr_and_structure():
    """Why digital pages are fast: shipped router leaves the text layer alone."""
    page = _page(chars=400, needs_ocr=False)
    assert classify_page(page) == PageClass.TEXT_RICH
    decision = route_page(page, QualityMode.BALANCED)
    assert decision.run_ocr is False
    assert decision.run_structure is False
    assert decision.run_vlm is False
    assert select_document_method([page], configured="auto") == "txt"
    assert page_wants_ocr(page, method="txt") is False


def test_scanned_page_triggers_ocr_not_structure():
    page = _page(chars=0, needs_ocr=True)
    images = [ImageRegion(bbox=BBox(x0=0, y0=0, x1=100, y1=100))]
    assert classify_page(page, images) == PageClass.SCANNED
    decision = route_page(page, QualityMode.BALANCED, images)
    assert decision.run_ocr is True
    assert decision.page_class == PageClass.SCANNED
    assert select_document_method([page, page], configured="auto") == "ocr"
    assert page_wants_ocr(page, method="ocr", allow_ocr=True) is True


def test_table_candidate_runs_structure_in_balanced():
    table_text = "Header 1 | Header 2 | Header 3\n---|---|---\n1 | 2 | 3\n4 | 5 | 6\n7 | 8 | 9\n10 | 11 | 12"
    page = _page(text=table_text)
    assert classify_page(page) == PageClass.TABLE_CANDIDATE
    decision = route_page(page, QualityMode.BALANCED)
    assert decision.run_structure is True
    assert decision.run_vlm is False


def test_max_quality_does_not_ocr_digital_tables():
    table_text = "Header 1 | Header 2 | Header 3\n---|---|---\n1 | 2 | 3\n4 | 5 | 6\n7 | 8 | 9\n10 | 11 | 12"
    page = _page(text=table_text)
    page.needs_ocr = False
    decision = route_page(page, QualityMode.MAX_QUALITY)
    assert decision.run_ocr is False
    assert decision.run_structure is True

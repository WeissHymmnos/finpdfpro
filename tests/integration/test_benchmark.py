"""Benchmark test stub for broker fixture corpus.

This is a collectable placeholder for T1. The full benchmark harness is T2.
Tests are intentionally empty — they verify the fixture corpus exists and is loadable.
"""
import json
import re
from pathlib import Path

import pytest

from finreportparser.types import BlockType

BROKER_DIR = Path(__file__).resolve().parent.parent / "fixtures" / "broker"


def _broker_fixtures() -> list[Path]:
    if not BROKER_DIR.exists():
        return []
    return sorted(BROKER_DIR.glob("broker_*.pdf"))


@pytest.fixture(scope="module")
def broker_corpus() -> list[Path]:
    return _broker_fixtures()


class TestBrokerCorpus:
    def test_corpus_has_at_least_5_pdfs(self, broker_corpus):
        assert len(broker_corpus) >= 5

    def test_each_pdf_has_matching_json(self, broker_corpus):
        for pdf_path in broker_corpus:
            json_path = pdf_path.with_suffix(".json")
            assert json_path.exists(), f"Missing ground-truth JSON for {pdf_path.name}"

    def test_json_has_required_fields(self, broker_corpus):
        for pdf_path in broker_corpus:
            json_path = pdf_path.with_suffix(".json")
            with open(json_path, encoding="utf-8") as f:
                truth = json.load(f)
            assert "tables" in truth
            assert "metrics" in truth
            assert "toc" in truth

    def test_at_least_one_cross_page_table(self, broker_corpus):
        has_cross_page = False
        for pdf_path in broker_corpus:
            json_path = pdf_path.with_suffix(".json")
            with open(json_path, encoding="utf-8") as f:
                truth = json.load(f)
            if truth.get("cross_page_tables"):
                has_cross_page = True
                break
        assert has_cross_page, "At least one fixture should have a cross-page table"


def clean_str(s: str) -> str:
    if not s:
        return ""
    s = re.sub(r'\s+', '', s)
    return s.lower()


def parse_markdown_table(md_text: str) -> dict | None:
    if not md_text:
        return None
    lines = [line.strip() for line in md_text.strip().split('\n') if line.strip()]
    table_lines = []
    for line in lines:
        if line.startswith('|') and line.endswith('|'):
            parts = [p.strip() for p in line.split('|')[1:-1]]
            if all(all(c in '-: ' for c in p) and len(p) > 0 for p in parts):
                continue
            table_lines.append(parts)
    if not table_lines:
        return None
    header = table_lines[0]
    rows = table_lines[1:]
    return {
        "header": header,
        "rows": len(rows),
        "cols": len(header) if header else 0,
        "cells": [cell for row in table_lines for cell in row]
    }


def compute_teds_proxy(gt_tables: list, pages: list) -> float:
    if not gt_tables:
        return 1.0
        
    scores = []
    for gt in gt_tables:
        page_num = gt.get("page")
        gt_rows = gt.get("rows", 0)
        gt_cols = gt.get("cols", 0)
        gt_header = gt.get("header", [])
        
        page = next((p for p in pages if p.page_num == page_num), None)
        if not page:
            scores.append(0.0)
            continue
            
        table_blocks = [b for b in page.blocks if b.type == BlockType.TABLE and b.text]
        
        if table_blocks:
            best_table_score = 0.0
            for tb in table_blocks:
                parsed = parse_markdown_table(tb.text)
                if parsed:
                    gt_h_set = {clean_str(h) for h in gt_header if h}
                    ext_h_set = {clean_str(h) for h in parsed["header"] if h}
                    if not gt_h_set and not ext_h_set:
                        header_sim = 1.0
                    elif not gt_h_set or not ext_h_set:
                        header_sim = 0.0
                    else:
                        header_sim = len(gt_h_set & ext_h_set) / len(gt_h_set | ext_h_set)
                        
                    row_sim = 1.0 - min(1.0, abs(gt_rows - parsed["rows"]) / max(1, gt_rows))
                    col_sim = 1.0 - min(1.0, abs(gt_cols - parsed["cols"]) / max(1, gt_cols))
                    dim_sim = (row_sim + col_sim) / 2.0
                    
                    table_score = 0.5 * header_sim + 0.5 * dim_sim
                    if table_score > best_table_score:
                        best_table_score = table_score
            scores.append(best_table_score)
        else:
            gt_h_set = {clean_str(h) for h in gt_header if h}
            if not gt_h_set:
                scores.append(0.0)
                continue
                
            page_text = clean_str("".join(b.text for b in page.blocks if b.text))
            matched = sum(1 for h in gt_h_set if h in page_text)
            header_sim = matched / len(gt_h_set)
            
            table_score = 0.5 * header_sim + 0.5 * 0.0
            scores.append(table_score)
            
    return sum(scores) / len(scores)


def compute_metric_scores(gt_metrics: list, ext_metrics: list) -> tuple[float, float]:
    if not gt_metrics:
        return 1.0, 1.0
        
    from finreportparser.fusion.terms import canonicalize
    
    matched_count = 0
    correct_unit_count = 0
    
    for gt in gt_metrics:
        gt_name = gt.get("name", "")
        gt_unit = gt.get("unit", "")
        gt_page = gt.get("page")
        
        matched_ext = None
        for ext in ext_metrics:
            if canonicalize(ext.name) == canonicalize(gt_name):
                if ext.page_num == gt_page:
                    matched_ext = ext
                    break
                if matched_ext is None:
                    matched_ext = ext
                    
        if matched_ext is not None:
            matched_count += 1
            ext_unit = matched_ext.unit or ""
            if clean_str(ext_unit) == clean_str(gt_unit):
                correct_unit_count += 1
                
    recall = matched_count / len(gt_metrics)
    unit_acc = correct_unit_count / matched_count if matched_count > 0 else 0.0
    
    return recall, unit_acc


@pytest.fixture(scope="module")
def benchmark_results(broker_corpus) -> dict:
    if not broker_corpus:
        pytest.skip("Broker corpus is empty")
        
    from finreportparser.pipeline.orchestrator import parse_pdf
    from finreportparser.config import load_config
    
    config = load_config(overrides={"mode": "fast"})
    
    fixtures_data = {}
    total_teds = 0.0
    total_recall = 0.0
    total_unit_acc = 0.0
    count = 0
    
    for pdf_path in broker_corpus:
        json_path = pdf_path.with_suffix(".json")
        if not json_path.exists():
            continue
            
        with open(json_path, encoding="utf-8") as f:
            truth = json.load(f)
            
        doc = parse_pdf(pdf_path, config=config)
        
        teds = compute_teds_proxy(truth.get("tables", []), doc.pages)
        
        recall, unit_acc = compute_metric_scores(truth.get("metrics", []), doc.metrics)
        
        fixtures_data[pdf_path.stem] = {
            "teds": teds,
            "metric_recall": recall,
            "unit_accuracy": unit_acc
        }
        
        total_teds += teds
        total_recall += recall
        total_unit_acc += unit_acc
        count += 1
        
    if count == 0:
        pytest.skip("No valid fixtures with ground-truth JSON found")
        
    report = {
        "teds": total_teds / count,
        "metric_recall": total_recall / count,
        "unit_accuracy": total_unit_acc / count,
        "fixtures": fixtures_data
    }
    
    report_path = Path(".sisyphus/evidence/benchmark-report.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
        
    return report


class TestBenchmarkEvaluation:
    def test_benchmark_skips_empty_corpus(self, broker_corpus):
        if not broker_corpus:
            pytest.skip("Broker corpus is empty")

    def test_benchmark_produces_report(self, benchmark_results):
        report_path = Path(".sisyphus/evidence/benchmark-report.json")
        assert report_path.exists(), "Benchmark report JSON was not written"
        with open(report_path, encoding="utf-8") as f:
            report = json.load(f)
        assert "teds" in report
        assert "metric_recall" in report
        assert "unit_accuracy" in report
        assert "fixtures" in report

    def test_benchmark_scores_in_range(self, benchmark_results):
        assert 0.0 <= benchmark_results["teds"] <= 1.0
        assert 0.0 <= benchmark_results["metric_recall"] <= 1.0
        assert 0.0 <= benchmark_results["unit_accuracy"] <= 1.0
        
        for fixture, scores in benchmark_results["fixtures"].items():
            assert 0.0 <= scores["teds"] <= 1.0
            assert 0.0 <= scores["metric_recall"] <= 1.0
            assert 0.0 <= scores["unit_accuracy"] <= 1.0

    def test_benchmark_report_contains_all_fixtures(self, broker_corpus, benchmark_results):
        for pdf_path in broker_corpus:
            assert pdf_path.stem in benchmark_results["fixtures"]

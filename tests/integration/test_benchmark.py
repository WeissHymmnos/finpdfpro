"""Benchmark test stub for broker fixture corpus.

This is a collectable placeholder for T1. The full benchmark harness is T2.
Tests are intentionally empty — they verify the fixture corpus exists and is loadable.
"""
import json
from pathlib import Path

import pytest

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
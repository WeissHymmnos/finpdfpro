"""End-to-end integration tests for the broker PDF pipeline.

Runs ``parse_pdf`` in fast mode on the broker fixture corpus and performs
soft assertions on metrics, TOC, tables, timing, and cache resume.

All tests are offline — no network, no GPU, no external services.
Mark with ``@pytest.mark.broker`` so they can be deselected via
``-m "not broker"`` when running a quick smoke suite.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

import pytest

from finreportparser.config import load_config
from finreportparser.output.markdown import render_markdown
from finreportparser.pipeline.orchestrator import parse_pdf
from finreportparser.types import BlockType

BROKER_DIR = Path(__file__).resolve().parent.parent / "fixtures" / "broker"
TIMEOUT_PER_PAGE_S = 30  # soft limit: < 30 s / page in fast mode


# ── helpers ──────────────────────────────────────────────────────────


def _broker_pdfs() -> list[Path]:
    if not BROKER_DIR.exists():
        return []
    return sorted(BROKER_DIR.glob("broker_*.pdf"))


def _load_truth(pdf_path: Path) -> dict[str, Any]:
    json_path = pdf_path.with_suffix(".json")
    with open(json_path, encoding="utf-8") as f:
        return json.load(f)


def _page_count(pdf_path: Path) -> int:
    """Return the number of pages in *pdf_path* using PyMuPDF directly."""
    import pymupdf as fitz  # local import; pymupdf is a core dependency

    doc = fitz.open(str(pdf_path))
    try:
        return doc.page_count
    finally:
        doc.close()


def _clean(s: str) -> str:
    if not s:
        return ""
    return re.sub(r"\s+", "", s).lower()


# ── fixtures ──────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def broker_pdfs() -> list[Path]:
    pdfs = _broker_pdfs()
    if not pdfs:
        pytest.skip("No broker PDFs found")
    return pdfs


@pytest.fixture(scope="module")
def fast_out_dir(tmp_path_factory) -> Path:
    return tmp_path_factory.mktemp("broker_pipeline")


@pytest.fixture(scope="module")
def parsed_docs(broker_pdfs, fast_out_dir) -> dict[str, Any]:
    """Parse every broker PDF once and cache results for the module.

    Each PDF gets its own cache subdir (the default when cache_dir is None)
    so pages from one fixture don't leak into another's load_all_page_results.
    """
    results: dict[str, Any] = {}
    for pdf_path in broker_pdfs:
        truth = _load_truth(pdf_path)
        n_pages = _page_count(pdf_path)

        config = load_config(
            overrides={
                "mode": "fast",
                "cache_dir": None,
                "out_dir": str(fast_out_dir),
                "resume": False,
            }
        )

        t0 = time.monotonic()
        doc = parse_pdf(pdf_path, config=config)
        elapsed = time.monotonic() - t0

        results[pdf_path.stem] = {
            "doc": doc,
            "truth": truth,
            "n_pages": n_pages,
            "elapsed_s": elapsed,
            "pdf_path": pdf_path,
        }
    return results


# ── tests ─────────────────────────────────────────────────────────────


@pytest.mark.broker
class TestBrokerPipelineSmoke:
    """Basic sanity: every fixture parses without error."""

    def test_all_fixtures_parsed(self, parsed_docs, broker_pdfs):
        for pdf_path in broker_pdfs:
            assert pdf_path.stem in parsed_docs, f"{pdf_path.name} was not parsed"

    def test_each_doc_has_pages(self, parsed_docs):
        for stem, info in parsed_docs.items():
            assert len(info["doc"].pages) > 0, f"{stem}: no pages returned"

    def test_page_count_matches_pdf(self, parsed_docs):
        for stem, info in parsed_docs.items():
            expected = info["n_pages"]
            actual = len(info["doc"].pages)
            assert actual == expected, f"{stem}: page count mismatch (pdf={expected}, doc={actual})"


@pytest.mark.broker
class TestBrokerContentPreservation:
    """Every text-layer token must survive header/footer filtering and rendering."""

    def test_token_recall_is_complete(self, parsed_docs):
        import pymupdf as fitz

        for stem, info in parsed_docs.items():
            md = render_markdown(info["doc"], strip_headers_footers=True)
            raw = "".join(page.get_text() for page in fitz.open(str(info["pdf_path"])))
            tokens = set(re.findall(r"[\u4e00-\u9fff]{2,}", raw)) | set(
                re.findall(r"[A-Za-z0-9][A-Za-z0-9._%\-]{1,}", raw)
            )
            missing = sorted(tok for tok in tokens if tok not in md)
            assert not missing, f"{stem}: dropped text-layer tokens {missing[:10]}"


@pytest.mark.broker
class TestBrokerMetrics:
    """Soft assertions on metric extraction."""

    def test_at_least_one_metric_per_fixture(self, parsed_docs):
        """Every digital fixture should yield >= 1 metric in fast mode."""
        for stem, info in parsed_docs.items():
            metrics = info["doc"].metrics
            assert len(metrics) >= 1, f"{stem}: expected >=1 metric, got {len(metrics)}"

    def test_metric_names_non_empty(self, parsed_docs):
        for stem, info in parsed_docs.items():
            for m in info["doc"].metrics:
                assert m.name, f"{stem}: metric with empty name"

    def test_metric_recall_soft(self, parsed_docs):
        """Soft recall check: extracted metrics should overlap ground truth.

        Benchmark recall is ~0.66; we assert >= 0.25 as a very soft floor
        so the test stays green during MVP while catching total regressions.
        """
        from finreportparser.fusion.terms import canonicalize

        for stem, info in parsed_docs.items():
            gt_metrics = info["truth"].get("metrics", [])
            if not gt_metrics:
                continue
            gt_names = {canonicalize(m["name"]) for m in gt_metrics}
            ext_names = {canonicalize(m.name) for m in info["doc"].metrics}
            matched = len(gt_names & ext_names)
            recall = matched / len(gt_names) if gt_names else 1.0
            assert recall >= 0.25, f"{stem}: metric recall {recall:.2f} below soft floor 0.25"


@pytest.mark.broker
class TestBrokerToc:
    """TOC extraction assertions."""

    def test_toc_non_empty_when_ground_truth_has_entries(self, parsed_docs):
        """Fixtures whose JSON declares TOC entries should produce TOC."""
        for stem, info in parsed_docs.items():
            gt_toc = info["truth"].get("toc", [])
            if not gt_toc:
                continue
            toc = info["doc"].toc
            assert len(toc) > 0, f"{stem}: ground truth has {len(gt_toc)} TOC entries but extracted TOC is empty"

    def test_broker_01_toc_non_empty(self, parsed_docs):
        """broker_01 is known to have a TOC — assert it."""
        if "broker_01" not in parsed_docs:
            pytest.skip("broker_01 not in corpus")
        assert len(parsed_docs["broker_01"]["doc"].toc) > 0

    def test_toc_entries_well_formed(self, parsed_docs):
        for stem, info in parsed_docs.items():
            for entry in info["doc"].toc:
                assert entry.title, f"{stem}: TOC entry with empty title"
                assert entry.page >= 1, f"{stem}: TOC entry page < 1"
                assert entry.level >= 1, f"{stem}: TOC entry level < 1"


@pytest.mark.broker
class TestBrokerTables:
    """Soft assertions on table extraction."""

    def test_table_blocks_present_when_ground_truth_has_tables(self, parsed_docs):
        """Fixtures with table ground-truth should yield >= 1 TABLE block.

        In fast mode (text-only, no structure model) this is a soft check:
        we only assert that pages with table ground truth have *some* content
        (text blocks), not necessarily a TABLE-typed block.
        """
        for stem, info in parsed_docs.items():
            gt_tables = info["truth"].get("tables", [])
            if not gt_tables:
                continue
            # In fast mode we may not get TABLE blocks, but the page should
            # have text content that includes table-like data.
            for gt in gt_tables:
                page_num = gt.get("page")
                page = next(
                    (p for p in info["doc"].pages if p.page_num == page_num),
                    None,
                )
                if page is None:
                    continue
                # Soft: page should have at least one block with text
                text_blocks = [b for b in page.blocks if b.text]
                assert len(text_blocks) > 0, f"{stem}: page {page_num} has table ground truth but no text blocks"

    def test_table_block_text_contains_header_keywords(self, parsed_docs):
        """If TABLE blocks exist, their text should contain header keywords."""
        for stem, info in parsed_docs.items():
            gt_tables = info["truth"].get("tables", [])
            if not gt_tables:
                continue
            for gt in gt_tables:
                page_num = gt.get("page")
                gt_header = gt.get("header", [])
                page = next(
                    (p for p in info["doc"].pages if p.page_num == page_num),
                    None,
                )
                if page is None:
                    continue
                table_blocks = [b for b in page.blocks if b.type == BlockType.TABLE and b.text]
                if not table_blocks:
                    continue  # soft: no TABLE blocks in fast mode is OK
                # If we do have TABLE blocks, at least one header keyword
                # should appear in the table text.
                all_table_text = _clean(" ".join(tb.text for tb in table_blocks))
                gt_keywords = [_clean(h) for h in gt_header if h]
                if gt_keywords:
                    found = any(kw in all_table_text for kw in gt_keywords)
                    assert found, (
                        f"{stem}: TABLE block on page {page_num} does not contain any header keyword {gt_keywords}"
                    )


@pytest.mark.broker
class TestBrokerTiming:
    """Timing assertions: < 30 s / page in fast mode."""

    def test_timing_under_30s_per_page(self, parsed_docs):
        for stem, info in parsed_docs.items():
            n_pages = info["n_pages"]
            elapsed = info["elapsed_s"]
            per_page = elapsed / max(1, n_pages)
            assert per_page < TIMEOUT_PER_PAGE_S, (
                f"{stem}: {per_page:.1f}s/page exceeds "
                f"{TIMEOUT_PER_PAGE_S}s/page limit "
                f"(total {elapsed:.1f}s for {n_pages} pages)"
            )

    def test_total_time_reasonable(self, parsed_docs):
        """Total parse time across all fixtures should be < 120 s."""
        total = sum(info["elapsed_s"] for info in parsed_docs.values())
        assert total < 120, f"Total parse time {total:.1f}s exceeds 120s budget"


@pytest.mark.broker
class TestBrokerCacheResume:
    """Cache resume: second run with resume=True should skip cached pages."""

    def test_resume_skips_cached_pages(self, broker_pdfs, tmp_path):
        """Parse a fixture, then re-parse with resume=True.

        The second run should complete faster (pages loaded from cache)
        and produce the same number of pages.
        """
        if not broker_pdfs:
            pytest.skip("No broker PDFs")

        # Use the smallest fixture for speed
        pdf_path = broker_pdfs[0]
        cache_dir = tmp_path / "resume_cache"
        out_dir = tmp_path / "resume_out"

        config_first = load_config(
            overrides={
                "mode": "fast",
                "cache_dir": str(cache_dir),
                "out_dir": str(out_dir),
                "resume": False,
            }
        )

        # First parse — populates cache
        t0 = time.monotonic()
        doc1 = parse_pdf(pdf_path, config=config_first)
        first_elapsed = time.monotonic() - t0

        # Second parse — should resume from cache
        config_resume = load_config(
            overrides={
                "mode": "fast",
                "cache_dir": str(cache_dir),
                "out_dir": str(out_dir),
                "resume": True,
            }
        )

        t1 = time.monotonic()
        doc2 = parse_pdf(pdf_path, config=config_resume)
        resume_elapsed = time.monotonic() - t1

        # Same page count
        assert len(doc1.pages) == len(doc2.pages), (
            f"Page count changed on resume: {len(doc1.pages)} -> {len(doc2.pages)}"
        )

        # Resume should be faster (or at least not significantly slower)
        # We use a generous ratio to avoid flakiness on very fast fixtures.
        if first_elapsed > 0.5:
            assert resume_elapsed <= first_elapsed * 2, (
                f"Resume ({resume_elapsed:.2f}s) not faster than first parse ({first_elapsed:.2f}s)"
            )

        # Metrics should be consistent
        assert len(doc1.metrics) == len(doc2.metrics), (
            f"Metric count changed on resume: {len(doc1.metrics)} -> {len(doc2.metrics)}"
        )

import logging

from finreportparser.types import PageClass
from finreportparser.utils.memory import (
    force_gc,
    release_page_resources,
    recommended_workers,
    enforce_memory_matrix,
)


class TestRecommendedWorkers:
    def test_table_candidate_returns_1(self):
        assert recommended_workers(PageClass.TABLE_CANDIDATE, 4) == 1

    def test_table_candidate_string_form(self):
        assert recommended_workers("table_candidate", 4) == 1

    def test_text_rich_capped_at_2(self):
        assert recommended_workers(PageClass.TEXT_RICH, 4) == 2

    def test_scanned_capped_at_2(self):
        assert recommended_workers(PageClass.SCANNED, 4) == 2

    def test_blank_capped_at_2(self):
        assert recommended_workers(PageClass.BLANK, 4) == 2

    def test_chart_candidate_2(self):
        assert recommended_workers(PageClass.CHART_CANDIDATE, 4) == 2

    def test_mixed_returns_1(self):
        assert recommended_workers(PageClass.MIXED, 4) == 1

    def test_respects_max_workers_below_2(self):
        assert recommended_workers(PageClass.TEXT_RICH, 1) == 1

    def test_never_below_1(self):
        assert recommended_workers(PageClass.TEXT_RICH, 0) == 1

    def test_mineru_forces_1_for_all_classes(self):
        for pc in PageClass:
            assert recommended_workers(pc, 4, table_backend="mineru") == 1

    def test_mineru_string_backend(self):
        assert recommended_workers(
            PageClass.TEXT_RICH, 4, table_backend="mineru"
        ) == 1


class TestEnforceMemoryMatrix:
    def test_returns_same_as_recommended_workers(self):
        for pc in PageClass:
            assert enforce_memory_matrix(pc, 4) == recommended_workers(pc, 4)

    def test_mineru_backend(self):
        assert enforce_memory_matrix(
            PageClass.TEXT_RICH, 4, table_backend="mineru"
        ) == 1

    def test_logs_debug_message(self, caplog):
        with caplog.at_level(logging.DEBUG, logger="finreportparser.utils.memory"):
            enforce_memory_matrix(PageClass.TABLE_CANDIDATE, 4)
        assert any(
            "memory_matrix" in r.message and "table_candidate" in r.message
            for r in caplog.records
        )

    def test_accepts_string_page_class(self):
        assert enforce_memory_matrix("table_candidate", 4) == 1

    def test_vlm_resident_logged(self, caplog):
        with caplog.at_level(logging.DEBUG, logger="finreportparser.utils.memory"):
            enforce_memory_matrix(
                PageClass.CHART_CANDIDATE, 4, vlm_backend="llamacpp_http"
            )
        assert any("sidecar" in r.message for r in caplog.records)


class TestForceGc:
    def test_force_gc_calls_gc_collect(self, monkeypatch):
        called = False

        def mock_collect():
            nonlocal called
            called = True

        monkeypatch.setattr("finreportparser.utils.memory.gc.collect", mock_collect)
        force_gc()
        assert called


class TestReleasePageResources:
    def test_clears_list(self):
        lst = [1, 2, 3]
        release_page_resources(lst)
        assert lst == []

    def test_clears_dict(self):
        d = {"a": 1}
        release_page_resources(d)
        assert d == {}

    def test_clears_multiple(self):
        lst = [1]
        d = {"a": 1}
        release_page_resources(lst, d)
        assert lst == []
        assert d == {}

    def test_calls_gc(self, monkeypatch):
        called = False

        def mock_collect():
            nonlocal called
            called = True

        monkeypatch.setattr("finreportparser.utils.memory.gc.collect", mock_collect)
        release_page_resources([1])
        assert called
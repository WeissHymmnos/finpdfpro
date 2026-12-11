from scripts.compare_mineru import _aggregate


def test_aggregate_counts_errors_and_weights_tables() -> None:
    rows = [
        {
            "text_recall": 1.0,
            "metrics_hit": 2,
            "metrics_total": 2,
            "tables_detected": 1,
            "table_structure": 1.0,
            "cross_page_merge": 1,
            "table_truth_count": 2,
            "cross_truth_count": 1,
            "seconds": 1.0,
        },
        {
            "text_recall": 0.0,
            "metrics_hit": 0,
            "metrics_total": 2,
            "tables_detected": 0,
            "table_structure": 0.0,
            "cross_page_merge": None,
            "table_truth_count": 2,
            "cross_truth_count": 1,
            "seconds": 1.0,
            "error": "boom",
        },
    ]
    aggregate = _aggregate(rows)
    assert aggregate["files"] == 2
    assert aggregate["errors"] == 1
    assert aggregate["text_recall_mean"] == 0.5
    assert aggregate["metrics"] == "2/4"
    assert aggregate["cross_page_merge"] == "1/2"
    assert aggregate["table_composite_weighted"] == 0.5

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


def test_parse_tables_reads_html_tables() -> None:
    from scripts.compare_mineru import parse_tables

    markdown = (
        "<table><tbody>"
        "<tr><td>公司研发人员的数量</td><td>800</td></tr>"
        '<tr><td colspan="2">研发人员学历结构</td></tr>'
        "<tr><td>博士研究生</td><td>85</td></tr>"
        "</tbody></table>"
    )
    assert parse_tables(markdown) == [[["公司研发人员的数量", "800"], ["研发人员学历结构", ""], ["博士研究生", "85"]]]


def test_score_table_requires_label_and_value_in_same_row() -> None:
    from scripts.audit_real_table_continuity import score_table

    expected = [["公司研发人员的数量", "800"], ["60岁及以上", "15"]]
    split = [
        [["公司研发人员的数量", "800"], ["年龄结构类别", "年龄结构人数"]],
        [["60岁及以上", "15"]],
    ]
    merged = [[["公司研发人员的数量", "800"], ["60岁及以上", "15"]]]

    assert score_table(split, expected)["continuity"] is False
    assert score_table(split, expected)["rows_in_best_table"] == 1
    assert score_table(merged, expected)["continuity"] is True

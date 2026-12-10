"""Metric/table evaluators used by the fair MinerU comparison."""

from scripts.compare_mineru import metric_recall, parse_tables, table_scores


def test_metric_recall_accepts_aliases_and_thousands():
    metrics = [
        {"name": "营业收入", "value": 120.0},
        {"name": "总资产", "value": 5587116},
    ]
    md = "2025年营收120.0亿元。资产总额5,587,116百万元。"
    hits, total, missing = metric_recall(md, metrics)
    assert (hits, total) == (2, 2)
    assert missing == []


def test_parse_tables_detects_gfm_and_pipe_rows():
    gfm = "| A | B |\n| --- | --- |\n| 1 | 2 |"
    plain = "A | B\n1 | 2"
    assert len(parse_tables(gfm)) == 1
    assert len(parse_tables(plain)) == 1
    assert parse_tables("no table") == []


def test_table_scores_accept_merged_cross_page_table():
    truth = [
        {"page": 2, "rows": 5, "cols": 4, "header": ["年度", "营业收入", "归母净利润", "ROE"]},
        {"page": 3, "rows": 3, "cols": 4, "header": ["年度", "营业收入", "归母净利润", "ROE"]},
    ]
    merged = "| 年度 | 营业收入 | 归母净利润 | ROE |\n| --- | --- | --- | --- |\n" + "\n".join(
        f"| 20{20 + i}年 | {i} | {i} | {i}% |" for i in range(8)
    )
    result = table_scores(merged, truth, [{"header": truth[0]["header"], "total_rows": 8}])
    assert result["table_structure"] == 1.0
    assert result["cross_page_merge"] == 1

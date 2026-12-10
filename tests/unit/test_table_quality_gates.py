def test_chart_caption_headers_are_rejected() -> None:
    """Two 图N captions in the header are a chart legend, not a data table."""
    from finreportparser.fusion.table_quality import is_acceptable_table, score_table

    gfm = (
        "| 图39行业累计净流入金额因子 | 分组 | 月均 | 超额收益 | 图40 行业累计净流入金额因子rank | IC 时间序列 |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "|  | 1 | 2.1% | 1.2% |  |  |\n"
        "|  | 2 | 3.2% | 1.8% |  |  |"
    )
    assert not is_acceptable_table(gfm)
    assert score_table(gfm) < 0.42

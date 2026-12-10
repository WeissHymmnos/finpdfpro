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


def test_chart_axis_tick_table_rejected() -> None:
    """2-column numeric-only grids are chart axes, not data tables."""
    from finreportparser.fusion.table_quality import is_acceptable_table, score_table

    gfm = "| 0.8 | 2500 |\n| --- | --- |\n| 0.7 | 2000 |"
    assert score_table(gfm) < 0.42
    assert not is_acceptable_table(gfm)
    # A labelled 2-column table is still accepted.
    ok = "| 指标 | 数值 |\n| --- | --- |\n| 营收 | 100 |\n| 利润 | 20 |"
    assert is_acceptable_table(ok)


def test_sparse_chart_series_grid_rejected() -> None:
    """A wide grid with mostly empty cells is chart series data."""
    from finreportparser.fusion.table_quality import is_acceptable_table, score_table

    gfm = (
        "|  | 大卖成交金额占比 |  |  |  |  |  |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n"
        "|  |  |  |  | 0.84 |  |  |\n"
        "|  |  |  |  | 1.47 |  |  |"
    )
    assert score_table(gfm) < 0.42
    assert not is_acceptable_table(gfm)
    dense = "| 因子 | 1月 | 2月 | 3月 | 4月 | 5月 |\n| --- | --- | --- | --- | --- | --- |\n| A | 1 | 2 | 3 | 4 | 5 |"
    assert is_acceptable_table(dense)


def test_single_label_wide_header_rejected() -> None:
    """One label + numeric columns is a transposed chart series, not a table."""
    from finreportparser.fusion.table_quality import is_acceptable_table, score_table

    gfm = (
        "| 大卖成交金额占比 |  |  |  |  |  |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "|  | 0.84 | 1.47 | 2.04 | 0.14 | -3.47 |"
    )
    assert score_table(gfm) < 0.42
    assert not is_acceptable_table(gfm)

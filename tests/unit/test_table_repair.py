"""Generic table repair robustness tests (no model / no PDF)."""

from finreportparser.fusion.table_quality import is_acceptable_table, score_table
from finreportparser.fusion.table_repair import (
    apply_ocr_phrase_fixes,
    header_looks_glued,
    repair_table_gfm,
)


def test_phrase_fixes_premium_and_rating() -> None:
    s = apply_ocr_phrase_fixes("纯温价率因子 讨级、期限、规模 绝时价格")
    assert "纯债溢价率因子" in s
    assert "评级" in s
    assert "绝对价格" in s


def test_detect_glued_header() -> None:
    header = [
        "展示名称",
        "中性化处理",
        "年化收孟率平化波暗率最大W撒夏普比率因于ICRankIC超收盖",
        "",
        "",
        "",
        "",
        "",
        "",
    ]
    assert header_looks_glued(header)


def test_repair_glued_metric_header() -> None:
    """Classic failure mode: multi-metric header glued into one cell."""
    gfm = """| 展示名称 | 中性化处理 | 年化收孟率平化波暗率最大W撒夏普比率因于ICRankIC超收盖 |  |  |  |  |  |  |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| YTM | 讨级、期限、规模 | 14.17% | 11.99% | -9.16% | 1.17 | 7.24% | 10.11% | 6.90% |
| 纯温价率因子 | 讨级、期限、规模 | 14.98% | 12.82% | -13.87% | 1.16 | 8.08% | 12.83% | 7.88% |
| 绝时价格 | 行业、信用评线、制余期限、成交相、换手率 | 9.07% | 12.29% | -16.33% | 0.74 | 6.75% | 12.07% | 2.16% |
"""
    raw_score = score_table(gfm)
    result = repair_table_gfm(gfm)
    assert result.repaired
    assert any("split_glued" in a or "resplit" in a or "phrase" in a for a in result.actions)

    # Header should expose separate metric columns
    header_line = result.gfm.split("\n")[0]
    assert "年化收益率" in header_line
    assert "年化波动率" in header_line
    assert "最大回撤" in header_line
    assert "超额收益" in header_line
    assert "收孟" not in header_line
    assert "W撒" not in header_line

    # Body OCR phrases fixed
    assert "纯债溢价率因子" in result.gfm
    assert "绝对价格" in result.gfm
    assert "评级" in result.gfm
    assert "剩余期限" in result.gfm

    fixed_score = score_table(result.gfm)
    assert fixed_score > raw_score
    assert is_acceptable_table(result.gfm)


def test_repair_merged_numeric_cells() -> None:
    gfm = """| 名称 | 收益 | 回撤 |
| --- | --- | --- |
| A | 13.41% -17.69% | 0.91 |
"""
    # After repair with 3-col header, merged "13.41% -17.69%" should expand if short
    result = repair_table_gfm(gfm)
    # At minimum phrase layer should not crash
    assert result.gfm
    assert "A" in result.gfm


def test_expand_partial_glued_header_cells() -> None:
    """Multiple cells each glue two metrics — expand all, not just the fattest."""
    gfm = """| 展示名称 | 中性化处理 | 年化收益率年化波动率 |  | 最大回撤夏普比率 |  | 子IC | RankIC | 超额收益 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 债底距离 | 信用评级、剩余期限 | 14.09% | 12.65% | -13.68% | 1.11 | 0.08 | 0.14 | 6.95% |
| 纯债溢价率均值修复 | 信用评级、剩余期限 | 6.15% | 14.26% | -20.45% | 0.43 | 0.02 | 0.04 | -0.02% |
"""
    result = repair_table_gfm(gfm)
    header = result.gfm.split("\n")[0]
    assert "年化收益率" in header
    assert "年化波动率" in header
    assert "最大回撤" in header
    assert "夏普比率" in header
    assert "因子IC" in header
    assert "年化收益率年化波动率" not in header
    assert "最大回撤夏普比率" not in header
    assert is_acceptable_table(result.gfm)


def test_salvage_factor_table_from_chart_junk() -> None:
    """Chart date axes prepended to real factor table should be stripped."""
    factor_hdr = (
        "| 因子名称 | 年化收益率 | 年化波动率 最大回撤 | 夏普比率 | 卡玛比率 "
        "| 因子IC | RankIC | 超额收益 | 2022 年收益 | 2023 年收益 | 2024 年收益 "
        "| 2025 年收益 | 2026 年收益 |"
    )
    gfm = "\n".join(
        [
            "| 22-02 | 22-08 23-02 | 23-08 | 25-02 |  |",
            "| --- | --- | --- | --- | --- |",
            "| 资料来源：Wind，华泰研究 |  |  |  |  |",
            "| 图表21： | 绝对价格因子表现 |  |  |  |",
            factor_hdr,
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
            (
                "| 绝对价格 | 9.07% | 12.29% -16.33% | 0.74 | 0.56 | 0.04 | 0.06 | 2.16% "
                "| 1.00% | -5.00% | 10.00% | 20.00% | 1.00% |"
            ),
        ]
    )
    result = repair_table_gfm(gfm)
    assert any("salvage" in a for a in result.actions)
    header = result.gfm.split("\n")[0]
    assert "因子名称" in header or "年化收益率" in header
    assert "22-02" not in header
    assert "年化波动率" in header
    assert "最大回撤" in header
    # glued vol+drawdown split into two cells
    assert "12.29%" in result.gfm
    assert "-16.33%" in result.gfm
    assert "12.29% -16.33%" not in result.gfm
    assert is_acceptable_table(result.gfm)


def test_space_joined_header_metrics() -> None:
    gfm = (
        "| 因子名称 | 年化收益率 | 年化波动率 最大回撤 | 夏普比率 | 卡玛比率 因子IC "
        "| RankIC 超额收益 | 2022年收益 | 2023年收益 | 2024年收益 | 2025年收益 | 2026年收益 |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
        "| 期权价值 | 9.33% | 11.82% -17.01% | 0.79 | 0.55 5.70% | 6.70% 3.10% "
        "| 6.98% | -10.58% | 13.00% | 27.98% | 2.78% |\n"
    )
    result = repair_table_gfm(gfm)
    header = result.gfm.split("\n")[0]
    assert "年化波动率" in header
    assert "最大回撤" in header
    assert "卡玛比率" in header
    assert "因子IC" in header
    assert "年化波动率 最大回撤" not in header
    body = result.gfm.split("\n")[2]
    assert "11.82%" in body and "-17.01%" in body


def test_reject_chart_legend_quality() -> None:
    gfm = """| 第一组 第二组 | 第三组 第一组 | 第二组 第三组 |
| --- | --- | --- |
| 0.8 | 0.8 |  |
| 0.6 | 0.6 |  |
"""
    assert score_table(gfm) < 0.35
    assert not is_acceptable_table(gfm)


def test_benchmark_row_dash_placeholders() -> None:
    hdr = (
        "| 因子名称 | 年化收益率 | 年化波动率 | 最大回撤 | 夏普比率 | 卡玛比率 "
        "| 因子IC | RankIC | 超额收益 | 2022年收益 | 2023年收益 | 2024年收益 "
        "| 2025年收益 | 2026年收益 |"
    )
    gfm = (
        f"{hdr}\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
        "| 中证转债 | 2.97% | 9.60% | -16.80% | 0.31 0.18 - | - | - -10.29% -0.97% "
        "| 5.94% | 19.52% | -1.28% |  |  |  |  |\n"
    )
    result = repair_table_gfm(gfm)
    assert "0.31 0.18 -" not in result.gfm
    assert "| 0.31 |" in result.gfm or " 0.31 |" in result.gfm
    assert "-10.29%" in result.gfm


def test_split_name_plus_numbers_first_cell() -> None:
    hdr = (
        "| 因子名称 | 年化收益率 | 年化波动率 | 最大回撤 | 夏普比率 | 卡玛比率 "
        "| 因子IC | RankIC | 超额收益 | 2022年收益 | 2023年收益 | 2024年收益 "
        "| 2025年收益 | 2026年收益 |"
    )
    gfm = (
        f"{hdr}\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
        "| 复合因子 10.50% 13.53% -21.59% | 0.81 | 0.49 | 0.08 | 0.09 | 5.09% "
        "| 2.18% | 6.80% | 7.04% | 22.91% | 2.69% |  |  |  |\n"
    )
    result = repair_table_gfm(gfm)
    assert "复合因子 10.50%" not in result.gfm
    assert "| 复合因子 |" in result.gfm or result.gfm.startswith("| 复合因子")
    assert "10.50%" in result.gfm
    assert "13.53%" in result.gfm


def test_split_multi_bond_codes_in_cell() -> None:
    gfm = (
        "| 转债代码（复合因子） | 127047.SZ 113671.SH 127078.SZ "
        "| 123178.SZ 113676.SH 123146.SZ |\n"
        "| --- | --- | --- |\n"
        "| 转债名称（复合因子） | 特纸转债 沪工转债 森20转债 | 精筑转债 瑞达转债 三七转债 |\n"
    )
    result = repair_table_gfm(gfm)
    assert "127047.SZ 113671.SH" not in result.gfm
    assert "127047.SZ" in result.gfm
    assert "113671.SH" in result.gfm


def test_reject_cover_author_card() -> None:
    gfm = """| 2026 年5 月18 日│中国内地 深度研究 | SFC No. AMB145 | +(86) 10 6321 1166 |
| --- | --- | --- |
|  | 殷超 | 研究员 |
| 核心观点 | SAC No. S0570521010002 | yinchao014790@htsc.com |
"""
    assert score_table(gfm) < 0.35
    assert not is_acceptable_table(gfm)


def test_clean_table_not_destroyed() -> None:
    gfm = """| 展示名称 | 中性化处理 | 年化收益率 | 年化波动率 | 最大回撤 | 夏普比率 | 因子IC | RankIC | 超额收益 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| YTM | 评级、期限、规模 | 14.17% | 11.99% | -9.16% | 1.17 | 7.24% | 10.11% | 6.90% |
| 纯债溢价率因子 | 评级、期限、规模 | 14.98% | 12.82% | -13.87% | 1.16 | 8.08% | 12.83% | 7.88% |
"""
    result = repair_table_gfm(gfm)
    assert "YTM" in result.gfm
    assert "纯债溢价率因子" in result.gfm


def test_drop_empty_middle_column() -> None:
    """Text-layer misalignment often inserts a fully blank column."""
    gfm = """| 指标 |  | 2024年 | 2025年 |
| --- | --- | --- | --- |
| 营业收入 |  | 80.0亿元 | 100.0亿元 |
| 归母净利润 |  | 10.0亿元 | 12.3亿元 |
| ROE |  | 12.0% | 14.5% |
"""
    result = repair_table_gfm(gfm)
    assert any("drop_empty_cols" in a for a in result.actions)
    header = result.gfm.split("\n")[0]
    assert header.count("|") == 4  # 3 cells → 4 pipes
    assert "2024年" in header and "2025年" in header
    assert "|  |" not in result.gfm and "||" not in result.gfm.replace("| ---", "")
    # score should improve after drop
    assert score_table(result.gfm) > score_table(gfm)


def test_prefer_period_header_over_promoted_data_row() -> None:
    """Structure sometimes promotes the first data row into the header."""
    from finreportparser.fusion.table_quality import prefer_challenger_table

    good = """| 财务指标 | 2024年 | 2025年 |
| --- | --- | --- |
| 营业收入 | 80.0亿元 | 100.0亿元 |
| 归母净利润 | 10.0亿元 | 12.3亿元 |
"""
    bad = """| 营业收入 | 80.0亿元 | 100.0亿元 |
| --- | --- | --- |
| 归母净利润 | 10.0亿元 | 12.3亿元 |
"""
    assert score_table(good) > score_table(bad)
    assert prefer_challenger_table(good, bad) is False
    assert prefer_challenger_table(bad, good) is True
    assert is_acceptable_table(good)


def test_reject_english_prose_as_table() -> None:
    """Long English sentences mis-aligned into columns must fail the quality gate."""
    gfm = (
        "| To complete the analysis, we rerun Models "
        "| (1) to (3) during the COVID-19 crisis period. It "
        "| is important to note that there is no exact |\n"
        "| --- | --- | --- |\n"
        "| and universal definition for the period of the "
        "| crisis. In this paper, the COVID-19 crisis is "
        "| defined as January 2020 through December 2020. |\n"
    )
    assert score_table(gfm) < 0.42
    assert not is_acceptable_table(gfm)


def test_dual_decimal_locale_in_cells() -> None:
    from finreportparser.fusion.table_repair import dualize_decimal_cells, repair_table_gfm

    gfm = "| metric | value |\n| --- | --- |\n| rate | 57.1% |\n| other | 12.3% |"
    # Dual is export-only (not inside multi-pass repair)
    repaired = repair_table_gfm(gfm).gfm
    assert "57,1%" not in repaired
    dual = dualize_decimal_cells(repaired)
    assert "57.1%" in dual
    assert "57,1%" in dual
    # Multi-pass repair on clean (non-dual) GFM must stay stable
    r2 = repair_table_gfm(repaired)
    r3 = repair_table_gfm(r2.gfm)
    for g in (repaired, r2.gfm, r3.gfm):
        line = next(ln for ln in g.splitlines() if "57.1%" in ln)
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        assert "57.1%" in cells
        assert "1%" not in cells
        assert "57" not in cells
    # Dual is idempotent
    assert dualize_decimal_cells(dual) == dual


def test_collapse_exact_duplicate_percent_tokens() -> None:
    """Text-layer sometimes emits ``0.32% 0.32%``; collapse to one token."""
    from finreportparser.fusion.table_repair import dualize_decimal_cells

    gfm = "| a | b |\n| --- | --- |\n| x | 0.32% 0.32% |\n| y | 27.71% 27,71% |"
    out = dualize_decimal_cells(gfm)
    assert "0.32% 0.32%" not in out
    assert "| x | 0.32% |" in out or "0.32%" in out
    # locale dual kept
    assert "27.71%" in out and "27,71%" in out


def test_apply_ocr_phrase_fixes_preserves_locale_dual() -> None:
    """Comma→period OCR rewrite must not destroy ``6.50% 6,50%`` duals."""
    from finreportparser.fusion.table_repair import apply_ocr_phrase_fixes

    assert apply_ocr_phrase_fixes("6.50% 6,50%") == "6.50% 6,50%"
    # Isolated EU comma decimals still convert
    assert apply_ocr_phrase_fixes("ratio 1,16 is fine") == "ratio 1.16 is fine"


def test_phrase_fix_does_not_corrupt_guanyin_yu() -> None:
    """The common phrase 归因于 must not become 归因子 in body text."""
    assert apply_ocr_phrase_fixes("策略收益波动比归因于资产β") == "策略收益波动比归因于资产β"
    # The intended factor-header fix still works.
    assert apply_ocr_phrase_fixes("因于IC") == "因子IC"


def test_non_factor_performance_table_header_preserved() -> None:
    """A GMV performance table must keep 年化夏普比率/月度胜率 columns."""
    gfm = (
        "| 估计方法大类 | 估计方法小类 | 年化收益 | 年化波动 | 年化夏普比率 | 最大回撤 | 月度胜率 |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n"
        "| 样本协方差 | Sample | 1.41% | 17.03% | 8.30% | 59.49% | 51.32% |\n"
        "|  | Beta | 6.87% | 17.47% | 39.35% | 38.17% | 51.32% |\n"
        "|  | PCA | 3.37% | 18.96% | 17.77% | 52.95% | 52.98% |"
    )
    header = repair_table_gfm(gfm).gfm.split("\n")[0]
    assert "估计方法大类" in header
    assert "年化夏普比率" in header
    assert "月度胜率" in header
    assert "展示名称" not in header


def test_caption_row_is_not_used_as_header() -> None:
    """A leading 表12：… caption row must be dropped before header detection."""
    gfm = (
        "| 表12：2025 | 年6 | 月中证1000 |  | 预测调入股票名单 |  |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "| 代码 | 简称 | 行业 | 日均成交额 | 日均市值 | 估算权重 |\n"
        "| 002131.SZ | 利欧股份 | 传媒 | 17.51 | 176.37 | 0.37% |\n"
        "| 002240.SZ | 盛新锂能 | 有色金属 | 2.20 | 127.30 | 0.12% |"
    )
    result = repair_table_gfm(gfm)
    assert "drop_caption_row" in result.actions
    assert "表12" not in result.gfm.split("\n")[0]
    assert "002131.SZ" in result.gfm
    assert "002240.SZ" in result.gfm


def test_footer_row_is_dropped_not_table_rejected() -> None:
    """A footer row inside an extracted table is dropped; data rows survive."""
    gfm = (
        "| 代码 | 简称 | 行业 | 成交额 |\n"
        "| --- | --- | --- | --- |\n"
        "| 002131.SZ | 利欧股份 | 传媒 | 17.51 |\n"
        "| 请务必阅读正文之后的信息披露和法律声明 |  |  |  |"
    )
    result = repair_table_gfm(gfm)
    assert any(a.startswith("drop_junk") for a in result.actions)
    assert "002131.SZ" in result.gfm
    assert "请务必阅读正文之后" not in result.gfm


def test_text_only_table_header_not_flattened() -> None:
    """Rows with no codes/numbers stay data; do not flatten them into a header."""
    gfm = "| A | B |\n| --- | --- |\n| foo | bar |\n| baz | qux |"
    result = repair_table_gfm(gfm)
    assert "flatten_header_rows" not in result.actions
    assert "foo" in result.gfm and "baz" in result.gfm


def test_normal_financial_table_header_not_flattened() -> None:
    """A standard 指标/2024年/2025年 table must not be flattened."""
    gfm = (
        "| 指标 | 2024年 | 2025年 |\n"
        "| --- | --- | --- |\n"
        "| 营业收入 | 80.0亿元 | 100.0亿元 |\n"
        "| 归母净利润 | 10.0亿元 | 12.3亿元 |\n"
        "| ROE | 12.0% | 14.5% |"
    )
    result = repair_table_gfm(gfm)
    assert "flatten_header_rows" not in result.actions
    assert "指标" in result.gfm.split("\n")[0]
    assert "营业收入" in result.gfm and "归母净利润" in result.gfm


def test_thousands_separated_numbers_stay_one_cell() -> None:
    """465,739,076,702.23 must not be split into 465,739 | 076,702 | 23."""
    from finreportparser.fusion.table_repair import _split_all_numbers

    value = "465,739,076,702.23"
    assert _split_all_numbers(value) is None
    gfm = (
        "| 项目 | 2023年 | 2022年 |\n"
        "| --- | --- | --- |\n"
        f"| 营业收入 | {value} | 503,838,367,358.76 |\n"
        "| 净利润 | 12,162,684,368.86 | 22,617,778,516.45 |"
    )
    result = repair_table_gfm(gfm)
    assert value in result.gfm
    assert "| 465,739 |" not in result.gfm


def test_phone_number_row_is_not_date_axis_junk() -> None:
    """Phone numbers like 755-8988 must not trip the 22-01 date-axis filter."""
    from finreportparser.fusion.table_repair import _is_junk_table_row

    row = ["", "电话", "", "（+86）755-8988 8888-62126", "", "（+86）755-8988 8888-62126"]
    assert _is_junk_table_row(row) is False
    axis = ["22-01", "22-07", "", ""]
    assert _is_junk_table_row(axis) is True


def test_join_split_date_cells() -> None:
    from finreportparser.fusion.table_repair import repair_table_gfm

    gfm = "| 年度 | 值 |\n| --- | --- |\n| 2008 | -04 |\n| 2009 | -04 |"
    repaired = repair_table_gfm(gfm)
    assert "2008-04" in repaired.gfm
    assert "2009-04" in repaired.gfm


def test_join_split_date_cells_does_not_merge_year_with_negative_value() -> None:
    from finreportparser.fusion.table_repair import _join_split_date_cells

    rows, changed = _join_split_date_cells([["2023", "-5"]])
    assert rows == [["2023", "-5"]]
    assert changed is False


def test_two_level_header_parent_repeated() -> None:
    from finreportparser.fusion.table_repair import repair_table_gfm

    gfm = (
        "| 项目 | 2023年12月31日 | 2022年12月31日 |  | 比年初数增减 |\n"
        "| --- | --- | --- | --- | --- |\n"
        "|  |  | 调整前 | 调整后 | 调整后 |\n"
        "| 资产总额 | 1,504,850,172,117.83 | 1,757,124,444,202.95 | 1,757,804,935,896.04 | -14.39% |\n"
    )
    out = repair_table_gfm(gfm).gfm
    header = out.splitlines()[0]
    assert "2022年12月31日 调整前" in header
    assert "2022年12月31日 调整后" in header


def test_join_split_iso_year_month_day_cells() -> None:
    from finreportparser.fusion.table_repair import repair_table_gfm

    gfm = "| 日期 | 沪深300 | 中证500 |\n| --- | --- | --- |\n| 2026-03 | -02 | -0.37 |\n| 2026-03 | -03 | -0.10 |"
    out = repair_table_gfm(gfm).gfm
    assert "2026-03-02" in out
    assert "2026-03-03" in out
    assert "| 2026-03 | -02" not in out


def test_latexify_formula_table_cells() -> None:
    from finreportparser.fusion.table_repair import latexify_formula_table

    gfm = "| 类别 | 公式 |\n| --- | --- |\n| 因子 | ∑𝑁 𝑖=1 Long𝑖 |"
    out = latexify_formula_table(gfm)
    assert "| --- | --- |" in out
    assert "\\sum" in out
    assert "\\sum_{day=0}^{T}" in latexify_formula_table(
        "| 类别 | 公式 |\n| --- | --- |\n| 因子 | ∑𝑇 𝑑𝑎𝑦=0（∑𝑁 𝑖=1∆Long𝑖） |"
    )
    assert out.count("|") >= 4

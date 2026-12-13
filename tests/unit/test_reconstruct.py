from finreportparser.pipeline.reconstruct import (
    merge_page_content,
    reconstruct_document_pages,
    sort_blocks_reading_order,
)
from finreportparser.types import (
    BBox,
    BlockType,
    PageBlock,
    PageClass,
    PageResult,
)


def _block(btype: BlockType, y0: float, x0: float, text: str = "") -> PageBlock:
    return PageBlock(
        type=btype,
        bbox=BBox(x0=x0, y0=y0, x1=x0 + 50, y1=y0 + 20),
        text=text,
    )


def test_sort_basic_y_order():
    a = _block(BlockType.TEXT, y0=10, x0=0, text="A")
    b = _block(BlockType.TEXT, y0=200, x0=0, text="B")
    table = _block(BlockType.TABLE, y0=100, x0=0, text="| t |")
    result = sort_blocks_reading_order([b, table, a])
    assert [b.text for b in result] == ["A", "| t |", "B"]


def test_sort_multi_column_x_within_y_band():
    left = _block(BlockType.TEXT, y0=10, x0=0, text="L")
    right = _block(BlockType.TEXT, y0=10, x0=300, text="R")
    below = _block(BlockType.TEXT, y0=50, x0=0, text="D")
    result = sort_blocks_reading_order([below, right, left])
    assert [b.text for b in result] == ["L", "R", "D"]


def test_sort_y_band_rounding():
    a = _block(BlockType.TEXT, y0=12, x0=0, text="A")
    b = _block(BlockType.TEXT, y0=18, x0=0, text="B")
    result = sort_blocks_reading_order([b, a])
    assert [blk.text for blk in result] == ["A", "B"]


def test_sort_blocks_without_bbox_at_end():
    with_bbox = _block(BlockType.TEXT, y0=10, x0=0, text="has")
    no_bbox = PageBlock(type=BlockType.TEXT, text="no-bbox")
    result = sort_blocks_reading_order([no_bbox, with_bbox])
    assert [b.text for b in result] == ["has", "no-bbox"]


def test_merge_text_tables_images():
    text = _block(BlockType.TEXT, y0=10, x0=0, text="T")
    table = _block(BlockType.TABLE, y0=100, x0=0, text="| t |")
    image = _block(BlockType.IMAGE, y0=200, x0=0, text="[img]")
    result = merge_page_content([text], table_blocks=[table], image_placeholders=[image])
    assert [b.text for b in result] == ["T", "| t |", "[img]"]


def test_reconcile_keeps_narrative_next_to_table():
    """Body sentences that share metric names with a table must not be dropped."""
    from finreportparser.pipeline.reconstruct import reconcile_text_with_tables

    body = _block(
        BlockType.TEXT,
        y0=10,
        x0=0,
        text="2025年度，公司实现营业收入100.0亿元，归母净利润12.3亿元，样本编号0001。",
    )
    title = _block(BlockType.TEXT, y0=5, x0=0, text="【评测样例】财务摘要报告第0001号")
    row_echo = _block(BlockType.TEXT, y0=50, x0=0, text="营业收入\n80.0亿元\n100.0亿元")
    table = _block(
        BlockType.TABLE,
        y0=100,
        x0=0,
        text=(
            "| 财务指标 | 2024年 | 2025年 |\n"
            "| --- | --- | --- |\n"
            "| 营业收入 | 80.0亿元 | 100.0亿元 |\n"
            "| 归母净利润 | 10.0亿元 | 12.3亿元 |"
        ),
    )
    kept = reconcile_text_with_tables([title, body, row_echo], [table])
    texts = [b.text for b in kept]
    assert any("第0001号" in (t or "") for t in texts)
    assert any("样本编号0001" in (t or "") for t in texts)
    # pure table-row echoes may still be suppressed
    assert not any(t == "营业收入\n80.0亿元\n100.0亿元" for t in texts)


def test_merge_ocr_replaces_text_when_no_text():
    ocr = _block(BlockType.TEXT, y0=10, x0=0, text="OCR")
    table = _block(BlockType.TABLE, y0=100, x0=0, text="| t |")
    result = merge_page_content([], ocr_blocks=[ocr], table_blocks=[table])
    assert [b.text for b in result] == ["OCR", "| t |"]


def test_merge_prefers_text_when_both_present_no_needs_ocr():
    text = _block(BlockType.TEXT, y0=10, x0=0, text="TEXT")
    ocr = _block(BlockType.TEXT, y0=10, x0=0, text="OCR")
    result = merge_page_content([text], ocr_blocks=[ocr])
    assert [b.text for b in result] == ["TEXT"]


def test_merge_fail_closed_keeps_substantial_text_when_ocr_thin():
    from finreportparser.pipeline.reconstruct import SCAN_OCR_MIN_CHARS

    text = _block(BlockType.TEXT, y0=10, x0=0, text="A" * SCAN_OCR_MIN_CHARS)
    ocr = _block(BlockType.TEXT, y0=10, x0=0, text="xy")
    result = merge_page_content([text], ocr_blocks=[ocr], needs_ocr=True)
    texts = [b.text for b in result]
    assert "A" * SCAN_OCR_MIN_CHARS in texts
    assert "xy" not in texts  # too short to supplement


def test_merge_ocr_keeps_unique_text_tokens_for_present():
    text = _block(
        BlockType.TEXT,
        y0=200,
        x0=0,
        text="UniquePresentTokenABCDEF token that OCR missed entirely",
    )
    ocr = _block(
        BlockType.TEXT,
        y0=10,
        x0=0,
        text="Scanned body recovered by OCR with plenty of characters in this line.",
    )
    result = merge_page_content([text], ocr_blocks=[ocr], needs_ocr=True)
    blob = " ".join(b.text or "" for b in result)
    assert "Scanned body recovered" in blob
    assert "UniquePresentTokenABCDEF" in blob


def test_merge_prefers_ocr_when_needs_ocr_true():
    text = _block(BlockType.TEXT, y0=10, x0=0, text="TEXT")
    ocr = _block(BlockType.TEXT, y0=10, x0=0, text="OCR")
    table = _block(BlockType.TABLE, y0=100, x0=0, text="| t |")
    result = merge_page_content([text], ocr_blocks=[ocr], table_blocks=[table], needs_ocr=True)
    assert [b.text for b in result] == ["OCR", "| t |"]


def test_merge_needs_ocr_false_with_text_uses_text():
    text = _block(BlockType.TEXT, y0=10, x0=0, text="TEXT")
    ocr = _block(BlockType.TEXT, y0=10, x0=0, text="OCR")
    result = merge_page_content([text], ocr_blocks=[ocr], needs_ocr=False)
    assert [b.text for b in result] == ["TEXT"]


def test_merge_prefers_ocr_when_text_stub_and_ocr_rich():
    text = _block(BlockType.TEXT, y0=10, x0=0, text="图")
    ocr = _block(
        BlockType.TEXT,
        y0=10,
        x0=0,
        text="这是一整段从扫描页 OCR 得到的正文内容，长度足够覆盖阈值。",
    )
    result = merge_page_content([text], ocr_blocks=[ocr], needs_ocr=False)
    assert result[0].text == ocr.text


def test_merge_needs_ocr_true_no_ocr_uses_text():
    text = _block(BlockType.TEXT, y0=10, x0=0, text="TEXT")
    result = merge_page_content([text], needs_ocr=True)
    assert [b.text for b in result] == ["TEXT"]


def test_merge_empty_inputs():
    assert merge_page_content([]) == []


def test_reconstruct_document_pages_resorts():
    page = PageResult(
        page_num=1,
        blocks=[
            _block(BlockType.TEXT, y0=200, x0=0, text="B"),
            _block(BlockType.TEXT, y0=10, x0=0, text="A"),
            _block(BlockType.TABLE, y0=100, x0=0, text="| t |"),
        ],
        classification=PageClass.TEXT_RICH,
        needs_ocr=False,
        width=612,
        height=792,
    )
    result = reconstruct_document_pages([page])
    assert len(result) == 1
    assert [b.text for b in result[0].blocks] == ["A", "| t |", "B"]
    assert result[0].page_num == 1
    assert result[0].classification == PageClass.TEXT_RICH
    assert result[0].width == 612


def test_reconstruct_does_not_mutate_input():
    page = PageResult(
        page_num=1,
        blocks=[
            _block(BlockType.TEXT, y0=200, x0=0, text="B"),
            _block(BlockType.TEXT, y0=10, x0=0, text="A"),
        ],
    )
    reconstruct_document_pages([page])
    assert [b.text for b in page.blocks] == ["B", "A"]


def test_reconstruct_multiple_pages():
    p1 = PageResult(page_num=1, blocks=[_block(BlockType.TEXT, y0=50, x0=0, text="p1b")])
    p2 = PageResult(page_num=2, blocks=[_block(BlockType.TEXT, y0=10, x0=0, text="p2a")])
    result = reconstruct_document_pages([p2, p1])
    assert result[0].page_num == 2
    assert result[1].page_num == 1


def test_promote_formulas_slices_bbox_per_line():
    """Formula promotion must give text/formula spans non-overlapping bboxes.

    Regression: every emitted span reused the whole multi-line block bbox, so
    reading-order sorters could place the formula before its preceding prose.
    """
    from finreportparser.pipeline.reconstruct import promote_formulas

    block = PageBlock(
        type=BlockType.TEXT,
        bbox=BBox(x0=0, y0=0, x1=100, y1=40),
        text="营业收入同比增长15.2%\ny = 0.5x + 3",
    )
    promoted = promote_formulas([block])
    prose = [b for b in promoted if b.type == BlockType.TEXT]
    formulas = [b for b in promoted if b.type == BlockType.FORMULA]
    assert len(prose) == 1 and len(formulas) == 1
    assert prose[0].bbox is not None and formulas[0].bbox is not None
    assert prose[0].bbox.y1 <= formulas[0].bbox.y0 + 2.0
    assert formulas[0].bbox.y1 <= 40.0 + 0.001
    assert formulas[0].bbox.y0 >= 18.0


def test_dedupe_contained_tables_keeps_richest_grid():
    """A tight/expanded duplicate and a headerless fragment collapse into one."""
    from finreportparser.pipeline.reconstruct import dedupe_contained_tables

    full = "| 指标 | 2024 | 2025 |\n| --- | --- | --- |\n| 收入 | 10 | 12 |\n| 利润 | 2 | 3 |"
    duplicate = "| 指标 | 2024 | 2025 |\n| --- | --- | --- |\n| 收入 | 10 | 12 |"
    fragment = "| 利润 | 2 | 3 |\n| --- | --- | --- |"
    blocks = [
        PageBlock(type=BlockType.TABLE, text=full, bbox=BBox(x0=10, y0=10, x1=200, y1=100)),
        PageBlock(type=BlockType.TABLE, text=duplicate, bbox=BBox(x0=20, y0=20, x1=190, y1=80)),
        PageBlock(type=BlockType.TABLE, text=fragment, bbox=BBox(x0=20, y0=82, x1=190, y1=95)),
    ]
    kept = dedupe_contained_tables(blocks)
    assert len(kept) == 1
    assert kept[0].text == full


def test_dedupe_keeps_side_by_side_tables():
    from finreportparser.pipeline.reconstruct import dedupe_contained_tables

    left = "| a | b |\n| --- | --- |\n| 1 | 2 |"
    right = "| c | d |\n| --- | --- |\n| 3 | 4 |"
    blocks = [
        PageBlock(type=BlockType.TABLE, text=left, bbox=BBox(x0=10, y0=10, x1=190, y1=100)),
        PageBlock(type=BlockType.TABLE, text=right, bbox=BBox(x0=210, y0=10, x1=390, y1=100)),
    ]
    assert len(dedupe_contained_tables(blocks)) == 2


def test_dedupe_overlapping_layouts_with_low_text_overlap():
    """Two extraction layouts of one region overlap spatially but share little text."""
    from finreportparser.pipeline.reconstruct import dedupe_contained_tables

    multi_header = (
        "|  |  | 极端流入 |  |\n| --- | --- | --- | --- |\n|  | 指标 | 未来1日 | 未来2日 |\n| A | 1 | 2 | 3 |"
    )
    single_header = "|  | 未来1日 | 未来2日 |\n| --- | --- | --- |\n| A | 2 | 3 |"
    blocks = [
        PageBlock(type=BlockType.TABLE, text=multi_header, bbox=BBox(x0=40, y0=66, x1=560, y1=179)),
        PageBlock(type=BlockType.TABLE, text=single_header, bbox=BBox(x0=49, y0=83, x1=556, y1=179)),
    ]
    kept = dedupe_contained_tables(blocks)
    assert len(kept) == 1
    assert kept[0].text == multi_header


def test_stitch_adjacent_row_fragments():
    """Row-by-row fragments (header 10 cols, data 11) merge into one table."""
    from finreportparser.pipeline.reconstruct import stitch_adjacent_table_fragments

    base = (
        "| 区间汇总 | 2013年 | 2014年 | 2015年 | 2016年 | 2017年 | 2018年 | 2019年 | 2020年 | 2021年 |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
        "| 年化收益 | 33.6% | 44.9% | 18.4% | 67.8% | 36.3% | 22.4% | 28.3% | 28.0% | 29.9% | 3.5% |"
    )
    fragment = (
        "| 最大回撤 | -5.2% | -3.0% | -3.9% | -5.2% | -2.8% | -1.8% | -3.5% | -1.9% | -4.3% | -1.7% |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
        "| 最大回撤 | -5.1% | -2.9% | -3.5% | -5.1% | -3.4% | -2.3% | -3.6% | -2.2% | -4.6% | -1.8% |"
    )
    blocks = [
        PageBlock(type=BlockType.TABLE, text=base, bbox=BBox(x0=130, y0=150, x1=546, y1=170)),
        PageBlock(type=BlockType.TABLE, text=fragment, bbox=BBox(x0=130, y0=171.7, x1=542, y1=252)),
    ]
    kept = stitch_adjacent_table_fragments(blocks)
    assert len(kept) == 1
    text = kept[0].text or ""
    assert "年化收益" in text and "最大回撤" in text
    assert text.count("最大回撤") == 2


def test_stitch_does_not_merge_tables_with_gap_or_bad_header():
    from finreportparser.pipeline.reconstruct import stitch_adjacent_table_fragments

    t1 = "| A | B |\n| --- | --- |\n| 1 | 2 |"
    t2 = "| 最大回撤 | -5.2% |\n| --- | --- |\n| 最大回撤 | -5.1% |"
    far = [
        PageBlock(type=BlockType.TABLE, text=t1, bbox=BBox(x0=10, y0=10, x1=200, y1=60)),
        PageBlock(type=BlockType.TABLE, text=t2, bbox=BBox(x0=10, y0=100, x1=200, y1=150)),
    ]
    assert len(stitch_adjacent_table_fragments(far)) == 2
    unrelated = [
        PageBlock(type=BlockType.TABLE, text=t1, bbox=BBox(x0=10, y0=10, x1=200, y1=60)),
        PageBlock(
            type=BlockType.TABLE, text="| X | Y |\n| --- | --- |\n| 3 | 4 |", bbox=BBox(x0=10, y0=61, x1=200, y1=110)
        ),
    ]
    assert len(stitch_adjacent_table_fragments(unrelated)) == 2


def test_heading_not_dropped_by_table_bbox():
    from finreportparser.pipeline.reconstruct import reconcile_text_with_bboxes

    heading = _block(BlockType.TEXT, y0=439, x0=73, text="2.2 主要会计数据和财务指标")
    table = _block(BlockType.TABLE, y0=155, x0=72, text="| a | b |")
    table.bbox = BBox(x0=72, y0=155, x1=530, y1=455)
    kept = reconcile_text_with_bboxes([heading], [table])
    assert any("2.2" in (b.text or "") for b in kept)


def test_unrelated_text_inside_table_bbox_is_kept():
    from finreportparser.pipeline.reconstruct import reconcile_text_with_bboxes

    row = _block(BlockType.TEXT, y0=500, x0=72, text="扣除非经常性损益后的加权平均净资产收益率(%)\n9.7\n10.1\n13.3")
    table = _block(BlockType.TABLE, y0=490, x0=72, text="| 项目 | 2023 | 2022 |\n| --- | --- | --- |\n| 其他 | 1 | 2 |")
    table.bbox = BBox(x0=72, y0=490, x1=530, y1=560)
    kept = reconcile_text_with_bboxes([row], [table])
    assert any("13.3" in (b.text or "") for b in kept)


def test_table_overlap_with_unique_number_is_kept():
    from finreportparser.pipeline.reconstruct import reconcile_text_with_bboxes

    row = _block(
        BlockType.TEXT,
        y0=500,
        x0=72,
        text="扣除非经常性损益后的加权平均净资产收益率(%)\n9.7\n10.1\n13.3",
    )
    table = _block(
        BlockType.TABLE,
        y0=490,
        x0=72,
        text=(
            "| 项目 | 2023 | 2022 |\n| --- | --- | --- |\n| 扣除非经常性损益后的加权平均净资产收益率(%) | 9.7 | 10.1 |"
        ),
    )
    table.bbox = BBox(x0=72, y0=490, x1=530, y1=560)
    kept = reconcile_text_with_bboxes([row], [table])
    assert any("13.3" in (b.text or "") for b in kept)


def test_dedupe_prefers_dense_grid_over_padded_duplicate():
    """Two extractors, same region: keep the well-formed grid, not the padded one."""
    from finreportparser.pipeline.reconstruct import dedupe_contained_tables

    padded = PageBlock(
        type=BlockType.TABLE,
        bbox=BBox(x0=40, y0=80, x1=560, y1=260),
        text=(
            "|  |  |  | 2022 年12 | 月31 | 日 |  | 比年初数增减 |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| 项目 | 2023 年12 月31 日 |  |  |  |  |  |  |\n"
            "| 资产总额 | 1,504,850,172,117.83 |  | 1,757,124,444,202.95 |  | 1,757,804,935,896.04 |  | -14.39% |\n"
        ),
    )
    dense = PageBlock(
        type=BlockType.TABLE,
        bbox=BBox(x0=40, y0=80, x1=560, y1=260),
        text=(
            "| 项目 | 2023 年12 月31 日 | 2022 年12 月31 日 | 比年初数增减 |\n"
            "| --- | --- | --- | --- |\n"
            "| 资产总额 | 1,504,850,172,117.83 | 1,757,124,444,202.95 | -14.39% |\n"
        ),
    )
    kept = dedupe_contained_tables([padded, dense])
    assert len(kept) == 1
    # The padded grid carries one more value; no data loss wins over tidiness.
    assert "1,757,804,935,896.04" in kept[0].text


def test_dedupe_prefers_dense_grid_when_both_are_complete():
    """Same numbers, but one extractor emitted empty padding columns."""
    from finreportparser.pipeline.reconstruct import dedupe_contained_tables

    padded = PageBlock(
        type=BlockType.TABLE,
        bbox=BBox(x0=40, y0=80, x1=560, y1=260),
        text=(
            "| 项目 | 2023 年 |  | 2022 年 |  |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| 资产总额 | 1,504,850,172,117.83 |  | 1,757,124,444,202.95 |  |\n"
        ),
    )
    dense = PageBlock(
        type=BlockType.TABLE,
        bbox=BBox(x0=40, y0=80, x1=560, y1=260),
        text=(
            "| 项目 | 2023 年 | 2022 年 |\n"
            "| --- | --- | --- |\n"
            "| 资产总额 | 1,504,850,172,117.83 | 1,757,124,444,202.95 |\n"
        ),
    )
    kept = dedupe_contained_tables([padded, dense])
    assert len(kept) == 1
    assert kept[0].text.splitlines()[0] == "| 项目 | 2023 年 | 2022 年 |"


def test_long_gamma_regression_formula_is_not_fake():
    from finreportparser.pipeline.reconstruct import is_fake_formula

    latex = "R_{it}= \\gamma _{0t}+ \\gamma _{1t}X_{1,i,t-1} + \\gamma _{2t}X_{2,i,t-1} + \\cdots + \\varepsilon _{it}"
    assert not is_fake_formula(latex)


def test_short_standalone_equation_is_not_whole_block_formula() -> None:
    from finreportparser.pipeline.reconstruct import _has_standalone_short_line

    assert _has_standalone_short_line("w=0\n= 0 =⇒ E[R_i] = 0") is True
    assert _has_standalone_short_line("R_t= μ+ B f_t+ ε_t\n(1.8)") is False


def test_overlapping_formula_fragments_sort_left_to_right() -> None:
    from finreportparser.pipeline.reconstruct import _sort_formula_runs

    prefix = PageBlock(
        type=BlockType.FORMULA,
        bbox=BBox(x0=240, y0=280, x1=295, y1=298),
        text="R_{i}= E[R_{i}] +",
    )
    summation = PageBlock(
        type=BlockType.FORMULA,
        bbox=BBox(x0=297, y0=270, x1=311, y1=309),
        text="\\sum_{k=1}^{K}",
    )
    operand = PageBlock(
        type=BlockType.FORMULA,
        bbox=BBox(x0=299, y0=278, x1=523, y1=303),
        text="\\beta_{ik}f_{k}+ \\varepsilon_{i}",
    )
    ordered = _sort_formula_runs([summation, prefix, operand])
    assert [b.text for b in ordered] == [prefix.text, summation.text, operand.text]


def test_model_formula_output_is_sanitized() -> None:
    from finreportparser.pipeline.reconstruct import promote_formulas
    from finreportparser.types import FormulaMeta

    class FakeRecognizer:
        def recognize(self, _image: bytes):
            return FormulaMeta(
                latex="```latex\n$$𝐸[𝑅𝑖] = 𝜆· 𝑅𝑓$$\n```",
                source="pix2text",
                display=True,
            )

    block = PageBlock(
        type=BlockType.TEXT,
        bbox=BBox(x0=10, y0=10, x1=200, y1=40),
        text="E[R𝑖] -R𝑓=",
    )
    out = promote_formulas(
        [block],
        recognizer=FakeRecognizer(),
        crop_callback=lambda _bbox: b"png",
        ocr_budget_box=[1],
    )
    formulas = [b for b in out if b.type == BlockType.FORMULA]
    assert formulas
    assert "```" not in formulas[0].text and "$" not in formulas[0].text
    assert "𝐸" not in formulas[0].text
    assert "\\lambda" in formulas[0].text


def test_dropped_table_header_is_salvaged_as_text() -> None:
    from finreportparser.pipeline.reconstruct import salvage_dropped_table_headers

    header = PageBlock(
        type=BlockType.TABLE,
        bbox=BBox(x0=0, y0=0, x1=100, y1=20),
        text="| 价差 | IF1212-IF1209 |\n| --- | --- |\n| 均值 | 4.0 |",
    )
    body = PageBlock(
        type=BlockType.TABLE,
        bbox=BBox(x0=0, y0=20, x1=100, y1=80),
        text="| 均值 | 4.0 |\n| --- | --- |\n| 收盘 | 5.0 |",
    )
    extra = salvage_dropped_table_headers([header, body], [body])
    assert len(extra) == 1
    assert "IF1212-IF1209" in extra[0].text
    assert extra[0].type == BlockType.TEXT


def test_cjk_header_survives_wide_formula_bbox() -> None:
    from finreportparser.pipeline.reconstruct import reconcile_text_with_bboxes

    header = PageBlock(
        type=BlockType.TEXT,
        bbox=BBox(x0=10, y0=10, x1=200, y1=30),
        text="因子类别\n因子基础算法（N＝排名，T=回溯周期）",
    )
    formula = PageBlock(
        type=BlockType.FORMULA,
        bbox=BBox(x0=0, y0=0, x1=300, y1=300),
        text="\\sum T day=0 \\Delta Long",
    )
    out = reconcile_text_with_bboxes([header], [formula])
    assert any("基础算法" in b.text for b in out)


def test_bibliography_entry_is_not_a_formula() -> None:
    from finreportparser.pipeline.reconstruct import promote_formulas

    block = PageBlock(
        type=BlockType.TEXT,
        bbox=BBox(x0=0, y0=0, x1=400, y1=20),
        text="[28] J.W. Kantelhardt, S.A. Zschiegner, E. Koscielny-Bunde, A. Bunde",
    )
    out = promote_formulas([block])
    assert out[0].type == BlockType.TEXT
    assert out[0].text == block.text


def test_short_axis_label_survives_table_reconcile() -> None:
    from finreportparser.pipeline.reconstruct import reconcile_text_with_tables

    label = PageBlock(type=BlockType.TEXT, bbox=BBox(x0=0, y0=0, x1=80, y1=10), text="delta=0.02")
    table = PageBlock(
        type=BlockType.TABLE,
        bbox=BBox(x0=0, y0=0, x1=300, y1=300),
        text="| 指标 | 2013 |\n| --- | --- |\n| 收益 | 0.02 |",
    )
    assert reconcile_text_with_tables([label], [table]) == [label]

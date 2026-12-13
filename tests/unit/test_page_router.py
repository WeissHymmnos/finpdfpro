from finreportparser.pipeline.page_router import classify_page, route_page
from finreportparser.types import BBox, BlockType, ImageRegion, PageBlock, PageClass, PageResult, QualityMode


def test_classify_blank():
    page = PageResult(page_num=1, blocks=[])
    assert classify_page(page) == PageClass.BLANK


def test_classify_text_rich():
    page = PageResult(
        page_num=1,
        blocks=[
            PageBlock(
                type=BlockType.TEXT, text="This is a very long text block that should be considered text rich. " * 10
            )
        ],
        needs_ocr=False,
    )
    assert classify_page(page) == PageClass.TEXT_RICH


def test_classify_scanned():
    page = PageResult(page_num=1, blocks=[], needs_ocr=True)
    images = [ImageRegion(bbox=BBox(x0=0, y0=0, x1=100, y1=100))]
    assert classify_page(page, images) == PageClass.SCANNED


def test_classify_table_candidate():
    page = PageResult(
        page_num=1,
        blocks=[
            PageBlock(
                type=BlockType.TEXT,
                text="Header 1 | Header 2 | Header 3\n---|---|---\n1 | 2 | 3\n4 | 5 | 6\n7 | 8 | 9\n10 | 11 | 12",
            )
        ],
    )
    assert classify_page(page) == PageClass.TABLE_CANDIDATE


def test_classify_chart_candidate():
    page = PageResult(page_num=1, blocks=[PageBlock(type=BlockType.TEXT, text="Figure 1: Revenue Growth")])
    images = [ImageRegion(bbox=BBox(x0=0, y0=0, x1=100, y1=100))]
    assert classify_page(page, images) == PageClass.CHART_CANDIDATE


def test_route_blank():
    page = PageResult(page_num=1, blocks=[])
    decision = route_page(page, QualityMode.BALANCED)
    assert decision.run_ocr is False
    assert decision.run_structure is False
    assert decision.run_vlm is False
    assert decision.page_class == PageClass.BLANK


def test_route_text_rich_balanced():
    page = PageResult(
        page_num=1,
        blocks=[
            PageBlock(
                type=BlockType.TEXT, text="This is a very long text block that should be considered text rich. " * 10
            )
        ],
        needs_ocr=False,
    )
    decision = route_page(page, QualityMode.BALANCED)
    assert decision.run_ocr is False
    assert decision.run_structure is False
    assert decision.run_vlm is False
    assert decision.page_class == PageClass.TEXT_RICH


class _Region:
    def __init__(self, label: str, confidence: float = 0.9):
        self.label = label
        self.confidence = confidence
        self.bbox = (0.0, 0.0, 10.0, 10.0)


def test_classify_table_caption_beats_figure_layout():
    page = PageResult(
        page_num=1,
        blocks=[PageBlock(type=BlockType.TEXT, text="表 3 主要财务指标 wireless grid")],
        needs_ocr=False,
    )
    images = [ImageRegion(bbox=BBox(x0=0, y0=0, x1=400, y1=300))]
    regions = [_Region("figure", 0.95)]
    assert classify_page(page, images, layout_regions=regions) == PageClass.TABLE_CANDIDATE


def test_route_scanned_table_caption_runs_structure_balanced():
    page = PageResult(
        page_num=1,
        blocks=[PageBlock(type=BlockType.TEXT, text="Table 2 old scan grid")],
        needs_ocr=True,
    )
    images = [ImageRegion(bbox=BBox(x0=0, y0=0, x1=100, y1=100))]
    decision = route_page(page, QualityMode.BALANCED, images)
    assert decision.page_class == PageClass.SCANNED
    assert decision.run_ocr is True
    assert decision.run_structure is True


def test_route_table_candidate_balanced():
    table_text = "Header 1 | Header 2 | Header 3\n---|---|---\n1 | 2 | 3\n4 | 5 | 6\n7 | 8 | 9\n10 | 11 | 12"
    page = PageResult(page_num=1, blocks=[PageBlock(type=BlockType.TEXT, text=table_text)])
    decision = route_page(page, QualityMode.BALANCED)
    assert decision.run_structure is True
    assert decision.run_vlm is False
    assert decision.page_class == PageClass.TABLE_CANDIDATE


def test_route_table_candidate_max_quality_skips_ocr():
    """Digital table pages should not burn OCR under max-quality."""
    table_text = "Header 1 | Header 2 | Header 3\n---|---|---\n1 | 2 | 3\n4 | 5 | 6\n7 | 8 | 9\n10 | 11 | 12"
    page = PageResult(
        page_num=1,
        blocks=[PageBlock(type=BlockType.TEXT, text=table_text)],
        needs_ocr=False,
    )
    decision = route_page(page, QualityMode.MAX_QUALITY)
    assert decision.page_class == PageClass.TABLE_CANDIDATE
    assert decision.run_structure is True
    assert decision.run_ocr is False


def test_route_chart_candidate_balanced():
    page = PageResult(page_num=1, blocks=[PageBlock(type=BlockType.TEXT, text="Figure 1: Revenue Growth")])
    images = [ImageRegion(bbox=BBox(x0=0, y0=0, x1=100, y1=100))]
    decision = route_page(page, QualityMode.BALANCED, images)
    assert decision.run_vlm is True
    assert decision.page_class == PageClass.CHART_CANDIDATE


def test_classify_chart_candidate_precise_keywords():
    images = [ImageRegion(bbox=BBox(x0=0, y0=0, x1=100, y1=100))]

    for kw in ["图 1", "图1", "图表", "figure", "chart", "图 12"]:
        page = PageResult(page_num=1, blocks=[PageBlock(type=BlockType.TEXT, text=f"Some text with {kw} here.")])
        assert classify_page(page, images) == PageClass.CHART_CANDIDATE


def test_classify_chart_candidate_bare_tu_no_images():
    page = PageResult(
        page_num=1,
        blocks=[PageBlock(type=BlockType.TEXT, text="这是一个包含图的文本，但是没有图片。" * 15)],
        needs_ocr=False,
    )
    assert classify_page(page) == PageClass.TEXT_RICH


def test_classify_chart_candidate_bare_tu_with_images():
    page = PageResult(
        page_num=1,
        blocks=[PageBlock(type=BlockType.TEXT, text="这是一个包含图的文本，并且有图片，但是没有精确的关键字。" * 10)],
    )
    images = [ImageRegion(bbox=BBox(x0=0, y0=0, x1=100, y1=100))]
    assert classify_page(page, images) == PageClass.MIXED


def test_route_thin_chart_candidate_runs_small_ocr_balanced():
    page = PageResult(page_num=1, blocks=[PageBlock(type=BlockType.TEXT, text="Figure 1: Revenue")])
    images = [ImageRegion(bbox=BBox(x0=0, y0=0, x1=100, y1=100))]
    decision = route_page(page, QualityMode.BALANCED, images)
    assert decision.page_class == PageClass.CHART_CANDIDATE
    assert decision.run_ocr is True


def test_route_text_rich_needs_ocr_skips_small_model_ocr() -> None:
    page = PageResult(
        page_num=1,
        blocks=[PageBlock(type=BlockType.TEXT, text="财务报表正文" * 30)],
        needs_ocr=True,
    )
    for mode in (QualityMode.FAST, QualityMode.BALANCED, QualityMode.MAX_QUALITY):
        assert route_page(page, mode).run_ocr is False

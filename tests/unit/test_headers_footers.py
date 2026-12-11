"""Header/footer stripping unit tests."""

from finreportparser.fusion.headers_footers import (
    collect_repeated_line_keys,
    filter_document_headers_footers,
    is_header_footer_text,
    strip_header_footer_lines,
)
from finreportparser.types import BBox, BlockType, PageBlock, PageResult


def test_disclaimer_footer() -> None:
    t = "免责声明和披露以及分析师声明是报告的一部分，请务必一起阅读。 8"
    assert is_header_footer_text(t)


def test_department_header() -> None:
    assert is_header_footer_text("固收研究")
    # A bare company/brand name is not enough by itself: without geometry or
    # cross-page repetition it can be legitimate body content. Do not hardcode
    # broker names as header/footer text.
    assert not is_header_footer_text("华泰证券")
    assert not is_header_footer_text("HUATAI SECURITIES")
    assert not is_header_footer_text("渤海证券")
    # Combined department + report-type (common single text span)
    assert is_header_footer_text("金融工程研究 证券研究报告")
    assert is_header_footer_text("固定收益研究 证券研究报告")
    # Word-export junk that leaks into body
    assert is_header_footer_text("[Table_MainInfo]")
    assert is_header_footer_text("[Table_Title] 相关研究")
    assert is_header_footer_text("OLE_LINK6")
    assert is_header_footer_text("docStart")
    assert is_header_footer_text("金融工程研究团队")
    assert is_header_footer_text("敬请参阅末页重要声明及评级说明2 / 22证券研究报告")


def test_body_not_removed() -> None:
    body = "我们先对50余个转债相关的因子进行单独回测。固收研究框架在正文中也会被讨论，但这是长段落。"
    assert not is_header_footer_text(body)


def test_strip_lines() -> None:
    text = "固收研究\n正文内容在这里\n免责声明和披露以及分析师声明是报告的一部分，请务必一起阅读。 3"
    out = strip_header_footer_lines(text)
    assert "固收研究" not in out
    assert "免责声明" not in out
    assert "正文内容在这里" in out


def test_geometry_top_band() -> None:
    page = PageResult(
        page_num=1,
        height=1000,
        width=700,
        blocks=[
            PageBlock(
                type=BlockType.TEXT,
                text="页眉部门",
                bbox=BBox(x0=50, y0=10, x1=200, y1=40),
            ),
            PageBlock(
                type=BlockType.TEXT,
                text="【评测样例】财务摘要报告第0001号",
                bbox=BBox(x0=50, y0=20, x1=400, y1=45),
            ),
            PageBlock(
                type=BlockType.TEXT,
                text="这是正文第一段，内容比较长，不应该被删掉。",
                bbox=BBox(x0=50, y0=200, x1=600, y1=280),
            ),
            PageBlock(
                type=BlockType.TEXT,
                text="免责声明和披露以及分析师声明是报告的一部分，请务必一起阅读。 1",
                bbox=BBox(x0=50, y0=940, x1=600, y1=980),
            ),
        ],
    )
    filtered = filter_document_headers_footers([page])[0]
    texts = [b.text for b in filtered.blocks]
    assert any("正文第一段" in (t or "") for t in texts)
    # Document titles in the top band must be kept (per-doc sample ids live there)
    assert any(t and "第0001号" in t for t in texts)
    # Bare short stubs may still be stripped
    assert not any(t == "页眉部门" for t in texts)
    assert not any(t and "免责声明" in t for t in texts)


def test_cross_page_repeat() -> None:
    pages = []
    for i in range(5):
        pages.append(
            PageResult(
                page_num=i + 1,
                height=1000,
                width=700,
                blocks=[
                    PageBlock(
                        type=BlockType.TEXT,
                        text="固收研究",
                        bbox=BBox(x0=50, y0=100, x1=150, y1=120),  # mid-ish but repeated
                    ),
                    PageBlock(
                        type=BlockType.TEXT,
                        text=f"第{i + 1}页独有正文段落内容足够长不会被误删。",
                        bbox=BBox(x0=50, y0=300, x1=500, y1=400),
                    ),
                ],
            )
        )
    keys = collect_repeated_line_keys(pages, min_pages=3)
    assert "固收研究" in keys
    filtered = filter_document_headers_footers(pages)
    for p in filtered:
        assert not any(b.text == "固收研究" for b in p.blocks)
        assert any("独有正文" in (b.text or "") for b in p.blocks)


def _top_block(text: str, y0: float = 25.0) -> PageBlock:
    return PageBlock(
        type=BlockType.TEXT,
        text=text,
        bbox=BBox(x0=50, y0=y0, x1=400, y1=y0 + 15),
    )


def test_top_band_subtitle_and_section_heading_kept() -> None:
    """Short top-band Chinese titles/subtitles are content, not headers."""
    page = PageResult(
        page_num=1,
        height=1000,
        width=700,
        blocks=[
            _top_block("某科技公司深度研究报告", 25),
            _top_block("——智能硬件赛道领军者", 47),
            _top_block("估值对比与敏感性分析", 27),
            _top_block("这是正文第一段，内容比较长，不应该被删掉。", 300),
        ],
    )
    filtered = filter_document_headers_footers([page])[0]
    texts = [b.text for b in filtered.blocks]
    assert "——智能硬件赛道领军者" in texts
    assert "估值对比与敏感性分析" in texts
    assert "某科技公司深度研究报告" in texts


def test_repeated_continuation_caption_kept() -> None:
    """A repeated continuation caption (财务数据预测表（续）) is content, not a header."""
    pages = [
        PageResult(
            page_num=i + 1,
            height=1000,
            width=700,
            blocks=[
                _top_block("财务数据预测表（续）", 27),
                PageBlock(
                    type=BlockType.TEXT,
                    text=f"第{i + 1}页独有正文段落内容足够长不会被误删。",
                    bbox=BBox(x0=50, y0=300, x1=500, y1=340),
                ),
            ],
        )
        for i in range(3)
    ]
    filtered = filter_document_headers_footers(pages)
    for page in filtered:
        texts = [b.text for b in page.blocks]
        assert "财务数据预测表（续）" in texts
        assert any("独有正文" in (t or "") for t in texts)


def test_short_body_line_in_outer_bottom_band_is_kept() -> None:
    """A last-paragraph line at ~91% height is body, not a footer."""
    page = PageResult(
        page_num=1,
        height=1000,
        width=700,
        blocks=[
            PageBlock(
                type=BlockType.TEXT,
                text="鉴于大多数趋势追踪策略的多资产特性，以及收益动态变化的随机性。",
                bbox=BBox(x0=50, y0=910, x1=600, y1=925),
            ),
            PageBlock(
                type=BlockType.TEXT,
                text="敬请阅读末页的重要说明  8",
                bbox=BBox(x0=50, y0=975, x1=600, y1=990),
            ),
        ],
    )
    filtered = filter_document_headers_footers([page])[0]
    texts = [b.text for b in filtered.blocks]
    assert any("鉴于大多数" in (t or "") for t in texts)
    assert not any(t and "敬请阅读末页" in t for t in texts)


def test_repeated_midpage_labels_are_not_headers() -> None:
    """Chart axis labels repeat mid-page; only edge repeats are headers."""
    pages = []
    for i in range(4):
        pages.append(
            PageResult(
                page_num=i + 1,
                height=1000,
                width=700,
                blocks=[
                    PageBlock(
                        type=BlockType.TEXT,
                        text="信号数量",
                        bbox=BBox(x0=200, y0=400, x1=260, y1=415),
                    ),
                    PageBlock(
                        type=BlockType.TEXT,
                        text="金融工程研究",
                        bbox=BBox(x0=50, y0=10, x1=150, y1=25),
                    ),
                    PageBlock(
                        type=BlockType.TEXT,
                        text=f"第{i + 1}页独有正文段落内容足够长不会被误删。",
                        bbox=BBox(x0=50, y0=300, x1=500, y1=340),
                    ),
                ],
            )
        )
    filtered = filter_document_headers_footers(pages)
    for page in filtered:
        texts = [b.text for b in page.blocks]
        assert "信号数量" in texts
        assert "金融工程研究" not in texts
        assert any("独有正文" in (t or "") for t in texts)

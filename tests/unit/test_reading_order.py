"""Multi-column reading order (Marker/MinerU-inspired)."""

from finreportparser.pipeline.reading_order import sort_blocks_reading_order
from finreportparser.types import BBox, BlockType, PageBlock


def _b(text: str, x0: float, y0: float, x1: float | None = None, y1: float | None = None) -> PageBlock:
    return PageBlock(
        type=BlockType.TEXT,
        text=text,
        bbox=BBox(x0=x0, y0=y0, x1=x1 if x1 is not None else x0 + 40, y1=y1 if y1 is not None else y0 + 15),
    )


def test_simple_order_top_to_bottom():
    blocks = [_b("B", 10, 100), _b("A", 10, 20)]
    ordered = sort_blocks_reading_order(blocks, mode="simple")
    assert [b.text for b in ordered] == ["A", "B"]


def test_columns_left_then_right():
    # Dual column: left x~50, right x~350, page width 600
    title = _b("Title full", 20, 10, x1=580, y1=30)
    left1 = _b("L1", 40, 80, x1=200)
    left2 = _b("L2", 40, 120, x1=200)
    right1 = _b("R1", 360, 80, x1=520)
    right2 = _b("R2", 360, 120, x1=520)
    ordered = sort_blocks_reading_order(
        [right2, left2, right1, left1, title],
        mode="columns",
        page_width=600,
    )
    texts = [b.text for b in ordered]
    assert texts[0] == "Title full"
    # After title: left column then right
    assert texts[1:3] == ["L1", "L2"]
    assert texts[3:5] == ["R1", "R2"]
    assert ordered[0].metadata and ordered[0].metadata.get("reading_order") == 0


def test_short_formula_is_not_full_width_banner():
    """Wide-bbox formula fragments must stay in the left column, not split it."""
    title = _b("Title full", 20, 10, x1=580, y1=30)
    l1 = _b("L1", 40, 80, x1=200)
    l2 = _b("L2", 40, 120, x1=200)
    r1 = _b("R1", 360, 80, x1=520)
    r2 = _b("R2", 360, 120, x1=520)
    formula = PageBlock(
        type=BlockType.FORMULA,
        text=r"w_i = 1/\sigma_i",
        bbox=BBox(x0=20, y0=100, x1=400, y1=112),
    )
    ordered = sort_blocks_reading_order(
        [r2, formula, l2, r1, l1, title],
        mode="columns",
        page_width=600,
    )
    texts = [b.text for b in ordered]
    assert texts == ["Title full", "L1", r"w_i = 1/\sigma_i", "L2", "R1", "R2"]


def test_reading_order_indices_assigned():
    blocks = [_b("A", 10, 10), _b("B", 10, 50)]
    ordered = sort_blocks_reading_order(blocks, mode="simple")
    assert [b.metadata.get("reading_order") for b in ordered] == [0, 1]

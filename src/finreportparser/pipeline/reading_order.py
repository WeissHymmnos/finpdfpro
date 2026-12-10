"""Reading-order reconstruction inspired by Marker / MinerU layout sorting.

- ``simple``: y-band then x (legacy).
- ``columns``: detect multi-column gaps (x-histogram), sort column-major
  left→right, top→bottom within each column — fixes dual-column research PDFs.
"""

from __future__ import annotations

from typing import Literal

from finreportparser.types import BBox, BlockType, PageBlock

ReadingOrderMode = Literal["simple", "columns"]


def sort_blocks_reading_order(
    blocks: list[PageBlock],
    *,
    mode: ReadingOrderMode = "columns",
    page_width: float | None = None,
    y_band: float = 10.0,
    stamp_indices: bool = True,
) -> list[PageBlock]:
    """Sort blocks into human reading order."""
    if mode == "simple":
        ordered = _sort_simple(blocks, y_band=y_band)
    else:
        ordered = _sort_columns(blocks, page_width=page_width, y_band=y_band)
    if stamp_indices:
        return assign_reading_order_indices(ordered)
    return ordered


def _sort_simple(blocks: list[PageBlock], *, y_band: float) -> list[PageBlock]:
    with_bbox = [b for b in blocks if b.bbox is not None]
    without_bbox = [b for b in blocks if b.bbox is None]

    def _key(b: PageBlock) -> tuple[float, float]:
        bb = b.bbox
        assert bb is not None
        return (round(bb.y0 / y_band) * y_band, bb.x0)

    with_bbox.sort(key=_key)
    return with_bbox + without_bbox


def _infer_page_width(blocks: list[PageBlock]) -> float:
    xs = [b.bbox.x1 for b in blocks if b.bbox is not None]
    return max(xs) if xs else 595.0


def _column_split_x(blocks: list[PageBlock], page_width: float) -> list[float]:
    """Find 1, 2, or 3 vertical column split points on multi-column pages."""
    centers: list[float] = []
    for blk in blocks:
        if blk.bbox is None:
            continue
        bw = blk.bbox.x1 - blk.bbox.x0
        if bw < page_width * 0.55:
            centers.append((blk.bbox.x0 + blk.bbox.x1) / 2.0)
    if len(centers) < 4:
        return []

    # Candidate splits from empty intervals between block center clusters
    ordered_x = sorted({round(c, 1) for c in centers})
    min_gap = page_width * 0.05
    splits: list[float] = []
    for x0, x1 in zip(ordered_x, ordered_x[1:], strict=False):
        gap = x1 - x0
        mid_x = (x0 + x1) / 2.0
        if gap >= min_gap and page_width * 0.15 < mid_x < page_width * 0.85:
            n_left = sum(1 for c in centers if c < mid_x)
            n_right = sum(1 for c in centers if c >= mid_x)
            if n_left >= 2 and n_right >= 2:
                splits.append(mid_x)

    splits.sort()
    merged_splits: list[float] = []
    for s in splits:
        if not merged_splits or (s - merged_splits[-1]) > page_width * 0.10:
            merged_splits.append(s)
    return merged_splits[:3]


def _sort_columns(
    blocks: list[PageBlock],
    *,
    page_width: float | None,
    y_band: float,
) -> list[PageBlock]:
    with_bbox = [b for b in blocks if b.bbox is not None]
    without_bbox = [b for b in blocks if b.bbox is None]
    if not with_bbox:
        return list(blocks)

    width = page_width if page_width and page_width > 0 else _infer_page_width(with_bbox)
    splits = _column_split_x(with_bbox, width)

    def _y_key(b: PageBlock) -> tuple[float, float]:
        bb = b.bbox
        assert bb is not None
        return (round(bb.y0 / y_band) * y_band, bb.x0)

    if not splits:
        with_bbox.sort(key=_y_key)
        return with_bbox + without_bbox

    # Partition blocks into full-width banners vs N columns
    full: list[PageBlock] = []
    cols: list[list[PageBlock]] = [[] for _ in range(len(splits) + 1)]

    for b in with_bbox:
        bb = b.bbox
        assert bb is not None
        cx = (bb.x0 + bb.x1) / 2.0
        if _is_full_width_banner(b, width):
            full.append(b)
        else:
            col_idx = 0
            for s in splits:
                if cx >= s:
                    col_idx += 1
            cols[col_idx].append(b)

    full.sort(key=_y_key)
    for c in cols:
        c.sort(key=_y_key)

    if not full:
        out: list[PageBlock] = []
        for c in cols:
            out.extend(c)
        return out + without_bbox

    # Merge: walk full-width as section breaks; body between is left-to-right columns
    full_ys = [(b.bbox.y0 if b.bbox else 0.0, b) for b in full]
    full_ys.sort(key=lambda t: t[0])

    result: list[PageBlock] = []
    prev_y = -1e9
    rem_cols = [list(c) for c in cols]

    for fy, fb in full_ys:
        for c_idx in range(len(rem_cols)):
            between_blocks = [b for b in rem_cols[c_idx] if prev_y <= (b.bbox.y0 if b.bbox else 0) < fy]
            result.extend(between_blocks)
            rem_cols[c_idx] = [b for b in rem_cols[c_idx] if (b.bbox.y0 if b.bbox else 0) >= fy]
        result.append(fb)
        prev_y = fy + 0.01

    for c in rem_cols:
        result.extend(c)

    return result + without_bbox


def assign_reading_order_indices(blocks: list[PageBlock]) -> list[PageBlock]:
    """Stamp ``metadata.reading_order`` 0..n-1 (MinerU layout.pdf style index)."""
    out: list[PageBlock] = []
    for i, b in enumerate(blocks):
        meta = dict(b.metadata or {})
        meta["reading_order"] = i
        out.append(b.model_copy(update={"metadata": meta}))
    return out


def _is_full_width_banner(block: PageBlock, page_width: float) -> bool:
    """True for titles/tables that interrupt columns; false for fake banners.

    Short formula fragments inherit a wide parent bbox after promotion; treating
    them as banners reorders column text (olmOCR ``order`` tests).
    """
    bb = block.bbox
    if bb is None or page_width <= 0:
        return False
    bw = bb.x1 - bb.x0
    bh = bb.y1 - bb.y0
    if bw < page_width * 0.55:
        return False
    if block.type == BlockType.TABLE:
        return True
    if block.type == BlockType.FORMULA:
        txt = block.text or ""
        if len(txt) < 160:
            return False
        return bh < 80 or bw >= page_width * 0.85
    # Titles / headers: wide and short. Body-height full-width blobs stay in columns
    # via center-x so dual-column text extracted as one wide box still clusters.
    if bh <= max(36.0, page_width * 0.08) or bw >= page_width * 0.90:
        return True
    return False


def bbox_area(b: BBox | None) -> float:
    if b is None:
        return 0.0
    return max(0.0, b.x1 - b.x0) * max(0.0, b.y1 - b.y0)

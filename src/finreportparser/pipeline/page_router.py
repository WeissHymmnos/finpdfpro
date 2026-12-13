import re
from dataclasses import dataclass

from finreportparser.types import BlockType, ImageRegion, PageClass, PageResult, QualityMode


@dataclass
class RouteDecision:
    run_ocr: bool
    run_structure: bool
    run_vlm: bool
    page_class: PageClass


_layout_detector = None

_TABLE_CAPTION_RE = re.compile(r"(?i)\btable\s*\d+|表\s*\d+")


def has_table_caption(text: str) -> bool:
    """True when the page names a numbered table (image/wireless table cue)."""
    return bool(text and _TABLE_CAPTION_RE.search(text))


def _page_text(page: PageResult) -> str:
    return "\n".join(b.text for b in page.blocks if b.type == BlockType.TEXT and b.text).strip()


def _get_layout_detector(config):
    """Lazy-load layout model if available."""
    global _layout_detector
    if _layout_detector is not None:
        return _layout_detector
    from pathlib import Path

    model_path = Path(config.model_dir) / "layout_detector.onnx"
    if not model_path.exists():
        return None
    from finreportparser.models.layout_detector import LayoutDetector

    _layout_detector = LayoutDetector(model_path)
    return _layout_detector


def classify_page(page: PageResult, images: list[ImageRegion] | None = None, *, layout_regions=None) -> PageClass:
    if images is None:
        images = []

    full_text = _page_text(page)
    has_text = len(full_text) > 0
    has_images = len(images) > 0
    table_caption = has_table_caption(full_text)

    if not has_text and not has_images:
        return PageClass.BLANK

    if page.needs_ocr or (not has_text and has_images):
        return PageClass.SCANNED

    # Table regions / captions beat figure layout — wireless image tables are
    # often tagged as "figure" by layout models.
    if layout_regions:
        table_regions = [r for r in layout_regions if r.label == "table" and r.confidence > 0.7]
        if table_regions or table_caption:
            return PageClass.TABLE_CANDIDATE
        figure_regions = [r for r in layout_regions if r.label == "figure" and r.confidence > 0.7]
        if figure_regions:
            return PageClass.CHART_CANDIDATE

    lines = full_text.split("\n")
    pipe_count = full_text.count("|")
    digit_heavy_lines = sum(1 for line in lines if sum(c.isdigit() for c in line) > len(line) * 0.3 and len(line) > 5)

    if pipe_count > 5 or digit_heavy_lines > 3:
        return PageClass.TABLE_CANDIDATE

    # Explicit TABLE/表 captions even when body is sparse (image tables)
    if table_caption:
        return PageClass.TABLE_CANDIDATE

    has_precise_chart_keyword = (
        "图表" in full_text.lower()
        or "figure" in full_text.lower()
        or "chart" in full_text.lower()
        or bool(re.search(r"图\s*[0-9一二三四五六七八九十]+", full_text))
    )

    if has_images and (len(full_text) < 200 or has_precise_chart_keyword):
        return PageClass.CHART_CANDIDATE

    if len(full_text) > 200 and not page.needs_ocr and not has_images:
        return PageClass.TEXT_RICH

    return PageClass.MIXED


def route_page(
    page: PageResult,
    mode: QualityMode | str,
    images: list[ImageRegion] | None = None,
    *,
    layout_regions=None,
) -> RouteDecision:
    if isinstance(mode, str):
        mode = QualityMode(mode)

    page_class = classify_page(page, images, layout_regions=layout_regions)

    run_ocr = False
    run_structure = False
    run_vlm = False

    full_text = _page_text(page)
    scan_table = page_class == PageClass.SCANNED and (has_table_caption(full_text) or full_text.count("|") > 5)

    if mode == QualityMode.FAST:
        if page_class != PageClass.BLANK and (page.needs_ocr or page_class == PageClass.SCANNED):
            # Text-rich needs_ocr pages are usually false positives from the
            # garble heuristic; replacing their text with small-model OCR loses
            # content. Real scans have little/no text and still run OCR.
            text_len = sum(len(b.text or "") for b in page.blocks if b.type == BlockType.TEXT)
            run_ocr = text_len < 80
    elif mode == QualityMode.BALANCED:
        if page_class != PageClass.BLANK and (page.needs_ocr or page_class == PageClass.SCANNED):
            # Text-rich needs_ocr pages are usually false positives from the
            # garble heuristic; replacing their text with small-model OCR loses
            # content. Real scans have little/no text and still run OCR.
            text_len = sum(len(b.text or "") for b in page.blocks if b.type == BlockType.TEXT)
            run_ocr = text_len < 80
        # Structure on table pages only — skip VLM here (major speed win:
        # logos/headers on table pages used to trigger SmolVLM per image).
        if page_class == PageClass.TABLE_CANDIDATE or scan_table:
            run_structure = True
        if page_class == PageClass.CHART_CANDIDATE:
            run_vlm = True
            # Small RapidOCR is cheap enough to read chart axis labels when
            # the text layer is thin; never OCR text-rich digital pages.
            text_len = sum(len(b.text or "") for b in page.blocks if b.type == BlockType.TEXT)
            if images and text_len < 120:
                run_ocr = True
        # MIXED: structure for digit-heavy tables; VLM only when images present
        if page_class == PageClass.MIXED:
            if images and len(images) >= 1:
                run_vlm = True
                text_len = sum(len(b.text or "") for b in page.blocks if b.type == BlockType.TEXT)
                if text_len < 120:
                    run_ocr = True
            # Heuristic: also run structure on mixed pages with many digits
            text_blocks = [b for b in page.blocks if b.type == BlockType.TEXT and b.text]
            full = "\n".join(b.text or "" for b in text_blocks)
            lines = full.split("\n")
            digit_heavy = sum(1 for line in lines if len(line) > 5 and sum(c.isdigit() for c in line) > len(line) * 0.3)
            if digit_heavy > 3 or full.count("%") >= 8:
                run_structure = True
    elif mode == QualityMode.MAX_QUALITY:
        # OCR only when scanned/garbled, or image-heavy pages with thin text
        # (avoid burning OCR on digital text-rich / table pages — quality loss).
        if page_class != PageClass.BLANK and (page.needs_ocr or page_class == PageClass.SCANNED):
            # Text-rich needs_ocr pages are usually false positives from the
            # garble heuristic; replacing their text with small-model OCR loses
            # content. Real scans have little/no text and still run OCR.
            text_len = sum(len(b.text or "") for b in page.blocks if b.type == BlockType.TEXT)
            run_ocr = text_len < 80
        elif page_class in (PageClass.CHART_CANDIDATE, PageClass.MIXED):
            text_len = sum(len(b.text or "") for b in page.blocks if b.type == BlockType.TEXT)
            if text_len < 80:
                run_ocr = True
        if page_class in (PageClass.TABLE_CANDIDATE, PageClass.MIXED) or scan_table:
            run_structure = True
    return RouteDecision(run_ocr=run_ocr, run_structure=run_structure, run_vlm=run_vlm, page_class=page_class)

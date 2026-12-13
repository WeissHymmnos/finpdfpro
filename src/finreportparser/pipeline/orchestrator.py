import logging
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from finreportparser.batch.cache import (
    PageCacheStore,
    canonical_mode_flags,
    compute_pdf_content_hash,
    page_cache_key,
)
from finreportparser.config import Config, load_config
from finreportparser.extract.pdf_images import extract_page_images, render_full_page
from finreportparser.extract.pdf_text import CorruptPdfError, extract_page_text, open_pdf
from finreportparser.extract.toc import extract_toc
from finreportparser.fusion.metrics import extract_metrics, extract_metrics_from_table
from finreportparser.fusion.quality import run_quality_checks
from finreportparser.fusion.tables_cross_page import merge_continued_tables
from finreportparser.output import write_document
from finreportparser.pipeline.page_router import route_page
from finreportparser.pipeline.reconstruct import (
    dedupe_contained_tables,
    merge_page_content,
    reconstruct_document_pages,
    stitch_adjacent_table_fragments,
)
from finreportparser.types import (
    BBox,
    BlockType,
    DocumentMetadata,
    DocumentResult,
    PageBlock,
    PageClass,
    QualityMode,
    TableExtract,
)
from finreportparser.utils.memory import release_page_resources

logger = logging.getLogger(__name__)

# Safety cap for pathological pages. Table-quality filters already drop chart
# legends/axes; this only stops runaway extraction, so keep it high enough to
# preserve every real row on multi-panel factor pages.
MAX_TABLES_PER_PAGE = 24


def ocr_lines_to_blocks(lines: list, *, min_confidence: float = 0.25) -> list[PageBlock]:
    """Convert OCR lines to text blocks; drop low-confidence / empty detections."""
    blocks = []
    for line in lines:
        text = (getattr(line, "text", None) or "").strip()
        if not text:
            continue
        conf = float(getattr(line, "confidence", 1.0) or 0.0)
        if conf < min_confidence:
            continue
        bbox = None
        raw_bb = getattr(line, "bbox", None)
        if raw_bb:
            try:
                xs = [p[0] for p in raw_bb]
                ys = [p[1] for p in raw_bb]
                if max(xs) - min(xs) >= 1e-3 or max(ys) - min(ys) >= 1e-3:
                    bbox = BBox(x0=min(xs), y0=min(ys), x1=max(xs), y1=max(ys))
            except (TypeError, ValueError, IndexError):
                bbox = None
        block_type = BlockType.TEXT
        meta = None
        etype = getattr(line, "type", "text")
        if etype in ("isolated", "embedding"):
            block_type = BlockType.FORMULA
            is_display = etype == "isolated"
            meta = {"formula_meta": {"latex": text, "source": "pix2text", "display": is_display, "eq_number": None}}
        elif etype == "table":
            block_type = BlockType.TABLE
        blocks.append(PageBlock(type=block_type, text=text, confidence=conf, bbox=bbox, metadata=meta))
    return blocks


def _is_noise_chart(chart_meta) -> bool:
    """Filter logos / empty VLM results that should not become chart blocks."""
    ctype = (getattr(chart_meta, "chart_type", None) or "").lower()
    desc = (getattr(chart_meta, "description", None) or "").strip()
    title = (getattr(chart_meta, "title", None) or "").strip()
    cls = getattr(chart_meta, "classification", None)
    conf = float(getattr(cls, "confidence", 0.0) or 0.0) if cls is not None else 0.0

    if ctype in ("other", "unknown", ""):
        # Keep only if description is substantive
        if len(desc) < 24 and conf < 0.55:
            return True
        noisy = ("logo", "watermark", "装饰", "页眉", "页脚", "unavailable", "disabled", "failed")
        blob = f"{title} {desc}".lower()
        if any(n in blob for n in noisy):
            return True
    return False


def _is_optional_structure_error(exc: ImportError) -> bool:
    """True only for a missing optional structure backend/dependency.

    A normal ``from our.module import renamed_symbol`` ImportError must not be
    downgraded to "backend not installed".
    """
    name = (getattr(exc, "name", "") or "").split(".")[0]
    if name in {"paddleocr", "paddlex", "paddle", "mineru", "magic_pdf", "rapid_table"}:
        return True
    message = str(exc).lower()
    return any(marker in message for marker in ("not installed", "unavailable", "requires additional dependencies"))


def create_structure_extractor(table_backend: str, *, enable_hpi: bool = False):
    """Construct the configured table-structure backend lazily."""
    if table_backend == "rapidtable":
        from finreportparser.ocr.rapid_table import RapidTableExtractor

        return RapidTableExtractor()
    if table_backend == "unlimited-ocr":
        from finreportparser.ocr.unlimited_ocr import UnlimitedOcrTableExtractor

        return UnlimitedOcrTableExtractor()
    if table_backend == "mineru":
        from finreportparser.ocr.mineru_backend import MinerUTableExtractor

        return MinerUTableExtractor()
    from finreportparser.ocr.structure import PaddleStructureExtractor

    return PaddleStructureExtractor()


def parse_pdf(
    pdf_path: Path | str,
    config: Config | None = None,
    *,
    out_dir: Path | str | None = None,
    resume: bool | None = None,
) -> DocumentResult:
    """Parse a PDF document end-to-end."""
    if config is None:
        config = load_config()

    pdf_path = Path(pdf_path)

    if out_dir is None:
        out_dir = Path(config.out_dir)
    else:
        out_dir = Path(out_dir)

    if resume is None:
        resume = config.resume

    stem = pdf_path.stem

    if getattr(config, "document_backend", "native") == "mistral":
        from finreportparser.ocr.mistral_ocr import parse_pdf_with_mistral

        logger.info("Parsing %s with Mistral cloud OCR", pdf_path.name)
        return parse_pdf_with_mistral(pdf_path, mode=str(config.mode))

    if config.cache_dir:
        cache_dir = Path(config.cache_dir)
    else:
        cache_dir = out_dir / stem / ".cache"

    cache_store = PageCacheStore(cache_dir)

    try:
        pdf_hash = compute_pdf_content_hash(pdf_path)
    except Exception as e:
        raise CorruptPdfError(f"Failed to hash PDF: {e}") from e

    mode_flags = canonical_mode_flags(
        config.mode,
        config.table_backend,
        config.vlm_backend,
        config.image_max_edge,
        prefer_text_tables=getattr(config, "prefer_text_tables", True),
        allow_structure=getattr(config, "allow_structure", True),
        allow_ocr=getattr(config, "allow_ocr", True),
        allow_vlm=getattr(config, "allow_vlm", False),
    )

    # Reuse heavy Paddle engines across pages to avoid reload/OOM (SIGBUS).
    inference_client = None
    inference_socket = getattr(config, "inference_socket", None)
    if getattr(config, "inference_mode", "inline") == "server" and inference_socket:
        from finreportparser.serve.client import InferenceClient

        inference_client = InferenceClient(Path(str(inference_socket)))

    shared_ocr_engine = None
    shared_structure_extractor = None
    shared_vlm = None

    def _get_ocr_engine():
        nonlocal shared_ocr_engine
        if shared_ocr_engine is None:
            if getattr(config, "ocr_backend", "paddle") == "unlimited-ocr":
                from finreportparser.ocr.unlimited_ocr import UnlimitedOcrEngine

                shared_ocr_engine = UnlimitedOcrEngine()
            elif getattr(config, "ocr_backend", "paddle") == "rapidocr":
                import importlib.util

                if importlib.util.find_spec("rapidocr_onnxruntime") is not None:
                    from finreportparser.ocr.rapid_ocr import RapidOcrEngine

                    shared_ocr_engine = RapidOcrEngine()
                else:
                    # Keep balanced usable on hosts that only have Paddle.
                    from finreportparser.ocr.paddle_ocr import PaddleOcrEngine

                    shared_ocr_engine = PaddleOcrEngine(enable_hpi=config.enable_hpi)
            elif getattr(config, "ocr_backend", "paddle") == "pix2text":
                from finreportparser.ocr.pix2text_ocr import Pix2TextOcrEngine

                shared_ocr_engine = Pix2TextOcrEngine()
            elif getattr(config, "ocr_backend", "paddle") == "mistral":
                from finreportparser.ocr.mistral_ocr import MistralOcrEngine

                shared_ocr_engine = MistralOcrEngine()
            else:
                from finreportparser.ocr.paddle_ocr import PaddleOcrEngine

                shared_ocr_engine = PaddleOcrEngine(enable_hpi=config.enable_hpi)
        return shared_ocr_engine

    def _get_structure_extractor():
        nonlocal shared_structure_extractor
        if shared_structure_extractor is None:
            shared_structure_extractor = create_structure_extractor(
                getattr(config, "table_backend", "paddle"),
                enable_hpi=getattr(config, "enable_hpi", False),
            )
        return shared_structure_extractor

    def _get_vlm():
        nonlocal shared_vlm
        if shared_vlm is None and config.vlm_backend != "none":
            from finreportparser.vlm.registry import get_vlm

            shared_vlm = get_vlm(config.vlm_backend)
        return shared_vlm

    vlm_budget = getattr(config, "vlm_budget_per_doc", 10)
    structure_pages_used = 0
    render_opts = {"edge": int(config.image_max_edge), "dpi": 150}
    page_keys: list[str] = []

    try:
        with open_pdf(pdf_path) as doc:
            page_limit = int(getattr(config, "max_pages", 0) or 0)
            total_pages = len(doc)
            if page_limit > 0:
                total_pages = min(total_pages, page_limit)
            for i, page in enumerate(doc):
                page_num = i + 1
                if page_limit > 0 and page_num > page_limit:
                    logger.info(
                        "Stopping early at max_pages=%d (pdf has more pages)",
                        page_limit,
                    )
                    break
                key = page_cache_key(pdf_hash, page_num, mode_flags)
                page_keys.append(key)

                if resume and cache_store.is_cached(key):
                    logger.debug("Skipping cached page %d", page_num)
                    continue

                import time

                t0_page = time.time()

                logger.info("Parsing page %d/%d", page_num, len(doc))
                page_result = extract_page_text(page, page_num)

                rendered_page_bytes = None
                render_opts["edge"] = int(config.image_max_edge)
                render_opts["dpi"] = 150

                def get_rendered_page(_page=page):
                    nonlocal rendered_page_bytes
                    if rendered_page_bytes is None:
                        rendered_page_bytes = render_full_page(
                            _page, max_edge=render_opts["edge"], dpi=render_opts["dpi"]
                        )
                    return rendered_page_bytes

                layout_regions = None
                from finreportparser.pipeline.page_router import _get_layout_detector

                layout_detector = _get_layout_detector(config)
                if layout_detector and (page_result.blocks or page.get_images(full=True)):
                    try:
                        import io

                        import numpy as np
                        from PIL import Image

                        pil_img = Image.open(io.BytesIO(get_rendered_page())).convert("RGB")
                        layout_regions = layout_detector.detect(np.array(pil_img))
                    except Exception as e:
                        logger.warning("Layout detection failed on page %d: %s", page_num, e)

                # Fast path: route with text only first; skip image decode on
                # pure-text / table pages (big speed win for long research PDFs).
                pre = route_page(page_result, config.mode, images=None, layout_regions=layout_regions)
                text_join = "\n".join(b.text or "" for b in page_result.blocks if b.text)
                chart_kw = "图表" in text_join or "Figure" in text_join or "figure" in text_join.lower()
                need_images = (
                    page_result.needs_ocr
                    or pre.page_class
                    in (
                        PageClass.SCANNED,
                        PageClass.CHART_CANDIDATE,
                        PageClass.MIXED,
                        PageClass.BLANK,
                    )
                    or chart_kw
                    or pre.run_vlm
                )
                if need_images:
                    if not page_result.blocks:
                        raw_imgs = page.get_images(full=True)
                        images = (
                            [] if not raw_imgs else extract_page_images(page, page_num, max_edge=config.image_max_edge)
                        )
                    else:
                        images = extract_page_images(page, page_num, max_edge=config.image_max_edge)
                    decision = route_page(page_result, config.mode, images, layout_regions=layout_regions)
                else:
                    images = []
                    decision = pre

                if getattr(config, "force_ocr", False):
                    decision.run_ocr = True

                text_chars_page = sum(len((b.text or "").strip()) for b in page_result.blocks)
                is_scan = decision.page_class == PageClass.SCANNED
                thin_text = text_chars_page < 80
                will_ocr = (decision.run_ocr and getattr(config, "allow_ocr", True)) or getattr(
                    config, "force_ocr", False
                )
                will_structure = decision.run_structure and getattr(config, "allow_structure", True)
                if will_ocr or will_structure:
                    if is_scan:
                        render_opts["edge"] = max(render_opts["edge"], 1280)
                        render_opts["dpi"] = 220
                        rendered_page_bytes = None
                    elif thin_text:
                        render_opts["edge"] = max(render_opts["edge"], 1024)
                        render_opts["dpi"] = 200
                        rendered_page_bytes = None

                ocr_blocks = None
                table_blocks = None

                # Short-circuit: blank pages skip rendering, OCR, structure, and VLM
                # entirely so render_full_page is never invoked.
                if decision.page_class == PageClass.BLANK:
                    page_result.classification = decision.page_class
                    cache_store.write_page(page_result, key)
                    release_page_resources(images, ocr_blocks, table_blocks, collect=config.mode != "fast")
                    continue

                from finreportparser.fusion.table_quality import (
                    is_acceptable_table,
                    score_table,
                )
                from finreportparser.fusion.table_repair import repair_table_gfm

                salvaged_text: list[PageBlock] = []

                def _accept_tables(
                    extracts: list,
                    *,
                    source: str,
                    _page_blocks: list = page_result.blocks,
                    _salvaged: list = salvaged_text,
                ) -> list[PageBlock]:
                    accepted: list[PageBlock] = []
                    for extract in extracts:
                        gfm_raw = extract if isinstance(extract, str) else extract.gfm
                        if not gfm_raw or not str(gfm_raw).strip():
                            continue
                        if isinstance(extract, str):
                            bbox = None
                        else:
                            bbox = extract.bbox
                        repair = repair_table_gfm(str(gfm_raw))
                        gfm = repair.gfm
                        force_formula = bool(getattr(extract, "formula_table", False))
                        if force_formula or is_acceptable_table(gfm):
                            accepted.append(
                                PageBlock(
                                    type=BlockType.TABLE,
                                    text=gfm,
                                    bbox=bbox,
                                    metadata={
                                        "table_source": source,
                                        "table_repaired": repair.repaired,
                                        "table_score": score_table(gfm),
                                        "formula_table": force_formula,
                                    },
                                )
                            )
                        else:
                            from finreportparser.pipeline.reconstruct import salvage_rejected_table_text

                            existing = "\n".join(b.text or "" for b in _page_blocks + _salvaged)
                            salvaged = salvage_rejected_table_text(gfm, existing)
                            if salvaged:
                                _salvaged.append(
                                    PageBlock(
                                        type=BlockType.TEXT,
                                        text=salvaged,
                                        bbox=bbox,
                                        metadata={"salvaged_table": True},
                                    )
                                )
                    return accepted

                # --- Zero-load path: text-layer tables (digital PDFs) ---
                # Still try when needs_ocr if the page has substantial text (English
                # papers used to be mis-flagged needs_ocr and skipped tables entirely).
                text_table_ok = False
                text_table_partial = False
                run_text_tables = getattr(config, "prefer_text_tables", True) and (
                    not page_result.needs_ocr or text_chars_page >= 40
                )
                if run_text_tables:
                    try:
                        from finreportparser.extract.text_tables import (
                            extract_tables_from_page,
                        )

                        text_extracts = extract_tables_from_page(page)
                        if text_extracts:
                            table_blocks = _accept_tables(text_extracts, source="text_layer")
                            if table_blocks:
                                scores = [(b.metadata or {}).get("table_score", 0.0) for b in table_blocks]
                                min_score = float(getattr(config, "text_table_min_score", 0.45))
                                text_table_ok = max(scores) >= min_score
                                # Partial: any accepted text table — enough to skip structure
                                # on balanced (avoids multi-minute PPStructure pages).
                                text_table_partial = max(scores) >= min(0.32, min_score)
                                logger.debug(
                                    "Page %d text-layer tables=%d max_score=%.2f ok=%s",
                                    page_num,
                                    len(table_blocks),
                                    max(scores),
                                    text_table_ok,
                                )
                    except Exception as e:
                        logger.debug("Text-layer tables failed page %d: %s", page_num, e)

                run_ocr = decision.run_ocr and getattr(config, "allow_ocr", True)
                if run_ocr:
                    try:
                        img_bytes = get_rendered_page()
                        if is_scan:
                            from finreportparser.utils.image_prep import prepare_scan_bytes

                            img_bytes = prepare_scan_bytes(img_bytes, max_edge=render_opts["edge"])
                        if inference_client:
                            from finreportparser.serve.protocol import TaskType

                            resp = inference_client.request(TaskType.OCR, img_bytes)
                            if resp.get("ok") and resp.get("result") is not None:
                                parsed_lines = [
                                    SimpleNamespace(
                                        text=d.get("text", ""),
                                        confidence=d.get("confidence", 1.0),
                                        bbox=d.get("bbox"),
                                        type=d.get("type", "text"),
                                    )
                                    for d in resp["result"]
                                ]
                                ocr_blocks = ocr_lines_to_blocks(parsed_lines)
                        else:
                            engine = _get_ocr_engine()
                            lines = engine.predict(img_bytes)
                            ocr_blocks = ocr_lines_to_blocks(lines)
                        ocr_n = sum(len((b.text or "").strip()) for b in (ocr_blocks or []))
                        if is_scan and ocr_n < 40 and not inference_client:
                            from finreportparser.utils.image_prep import prepare_scan_bytes

                            retry_bytes = render_full_page(page, max_edge=1600, dpi=300)
                            retry_bytes = prepare_scan_bytes(retry_bytes, max_edge=1600)
                            engine = _get_ocr_engine()
                            retry_lines = engine.predict(retry_bytes)
                            retry_blocks = ocr_lines_to_blocks(retry_lines)
                            retry_n = sum(len((b.text or "").strip()) for b in retry_blocks)
                            if retry_n > ocr_n:
                                ocr_blocks = retry_blocks
                    except ImportError as e:
                        if "not installed" not in str(e):
                            raise
                        logger.warning("OCR Engine not available, skipping OCR")
                    except Exception as e:
                        logger.warning("OCR failed on page %d: %s", page_num, e)

                # Structure only when allowed AND (text tables weak OR forced quality)
                need_structure = decision.run_structure and getattr(config, "allow_structure", True)
                image_table = (
                    decision.page_class == PageClass.TABLE_CANDIDATE
                    and thin_text
                    and not (text_table_ok or text_table_partial)
                )
                if need_structure and getattr(config, "structure_only_if_text_weak", True):
                    # Balanced: never run multi-minute PPStructure on digital pages.
                    # Text-layer tables + junk filters are the zero-extra-cost path.
                    # Exception: thin TABLE_CANDIDATE (captioned image / wireless tables).
                    # Scanned pages (needs_ocr) get at most one structure page/doc.
                    if image_table:
                        structure_pages_used += 1
                    elif text_table_ok or text_table_partial:
                        need_structure = False
                        logger.debug("Page %d skip structure (text tables sufficient)", page_num)
                    elif not page_result.needs_ocr:
                        need_structure = False
                        logger.debug("Page %d skip structure (digital balanced path)", page_num)
                    elif structure_pages_used >= 1:
                        need_structure = False
                        logger.debug("Page %d skip structure (scanned budget 1)", page_num)
                    else:
                        structure_pages_used += 1

                if need_structure:
                    try:
                        img_bytes = get_rendered_page()

                        if inference_client:
                            from finreportparser.serve.protocol import TaskType

                            resp = inference_client.request(TaskType.STRUCTURE, img_bytes)
                            extracts: list[Any] = []
                            if resp.get("ok") and resp.get("result") is not None:
                                for d in resp["result"]:
                                    if d.get("html"):
                                        dt = SimpleNamespace(
                                            html=d.get("html", ""),
                                            gfm=d.get("gfm", ""),
                                            bbox=d.get("bbox"),
                                            confidence=d.get("confidence", 1.0),
                                        )
                                        extracts.append(dt)
                                    else:
                                        extracts.append(TableExtract(gfm=d.get("gfm", "")))
                        else:
                            extractor = _get_structure_extractor()
                            if hasattr(extractor, "extract_tables"):
                                raw_extracts = extractor.extract_tables(img_bytes)
                            else:
                                gfm = extractor.extract_table(img_bytes)
                                raw_extracts = [gfm] if gfm.strip() else []

                            extracts = []
                            for item in raw_extracts:
                                if isinstance(item, str):
                                    extracts.append(TableExtract(gfm=item))
                                else:
                                    extracts.append(item)

                        struct_blocks = _accept_tables(extracts, source="structure")
                        # Prefer structure only when clearly better (score margin / richness)
                        if struct_blocks:
                            if not table_blocks:
                                table_blocks = struct_blocks
                            else:
                                from finreportparser.fusion.table_quality import (
                                    prefer_challenger_table_set,
                                )

                                t_gfms = [b.text or "" for b in table_blocks if b.text]
                                s_gfms = [b.text or "" for b in struct_blocks if b.text]
                                if prefer_challenger_table_set(t_gfms, s_gfms, margin=0.03):
                                    table_blocks = struct_blocks
                                    logger.debug(
                                        "Page %d prefer structure tables over text-layer",
                                        page_num,
                                    )
                                else:
                                    logger.debug(
                                        "Page %d keep text-layer tables (structure not better)",
                                        page_num,
                                    )
                    except ImportError as e:
                        # Only optional backend/dependency failures may degrade
                        # gracefully. A broken import inside our own table path
                        # must surface, not masquerade as an install problem.
                        if not _is_optional_structure_error(e):
                            raise
                        logger.warning("%s not available, skipping structure extraction: %s", config.table_backend, e)
                    except Exception as e:
                        logger.warning("Structure extraction failed on page %d: %s", page_num, e)

                run_vlm = decision.run_vlm and getattr(config, "allow_vlm", False) and config.vlm_backend != "none"
                if run_vlm and vlm_budget <= 0 and not chart_kw:
                    run_vlm = False
                    logger.debug("Page %d skip VLM (budget exhausted)", page_num)

                if run_vlm:
                    from finreportparser.vlm.chart_understanding import understand_chart

                    try:
                        vlm = _get_vlm()
                        # Speed: skip tiny logos; process largest images first; cap count
                        max_charts = int(getattr(config, "max_vlm_images", 4) or 4)
                        min_area = 80 * 80
                        candidates = []
                        for img in images:
                            if not img.bbox or not img.image_bytes:
                                continue
                            area = max(
                                0.0,
                                (img.bbox.x1 - img.bbox.x0) * (img.bbox.y1 - img.bbox.y0),
                            )
                            if area < min_area:
                                continue
                            candidates.append((area, img))
                        candidates.sort(key=lambda x: -x[0])
                        candidates = candidates[:max_charts]

                        for _area, img in candidates:
                            img_bytes = img.image_bytes
                            if not img_bytes:
                                continue

                            if vlm_budget > 0:
                                vlm_budget -= 1
                            elif not chart_kw:
                                continue

                            chart_meta = understand_chart(img_bytes, vlm)
                            if not chart_meta:
                                continue
                            if _is_noise_chart(chart_meta):
                                logger.debug(
                                    "Skipping noise chart type=%s title=%s",
                                    chart_meta.chart_type,
                                    chart_meta.title,
                                )
                                continue
                            chart_meta.bbox = img.bbox
                            page_result.blocks.append(
                                PageBlock(
                                    type=BlockType.CHART,
                                    bbox=img.bbox,
                                    text=chart_meta.description,
                                    metadata={"chart_meta": chart_meta.model_dump()},
                                )
                            )

                            # Mermaid only for framework/flowchart; pass type to skip re-classify
                            ctype = (chart_meta.chart_type or "").lower()
                            if ctype in ("framework", "flowchart") and vlm is not None:
                                if hasattr(vlm, "diagram_to_mermaid_candidates"):
                                    try:
                                        mermaid_candidates = vlm.diagram_to_mermaid_candidates(
                                            img_bytes, chart_type=ctype
                                        )
                                    except TypeError:
                                        mermaid_candidates = vlm.diagram_to_mermaid_candidates(img_bytes)
                                else:
                                    mermaid_candidates = []
                                for code in mermaid_candidates or []:
                                    from finreportparser.fusion.mermaid import (
                                        mermaid_or_fallback,
                                    )

                                    valid_code, fallback = mermaid_or_fallback(
                                        code,
                                        "Failed to generate valid Mermaid diagram.",
                                    )
                                    if valid_code:
                                        page_result.blocks.append(
                                            PageBlock(
                                                type=BlockType.MERMAID,
                                                bbox=img.bbox,
                                                text=valid_code,
                                                metadata={"mermaid": valid_code},
                                            )
                                        )
                    except Exception as e:
                        logger.warning("VLM failed on page %d: %s", page_num, e)

                layout_formulas = []
                if layout_regions:
                    for r in layout_regions:
                        if r.label == "isolate_formula":
                            layout_formulas.append(
                                PageBlock(
                                    type=BlockType.FORMULA,
                                    bbox=BBox(x0=r.bbox[0], y0=r.bbox[1], x1=r.bbox[2], y1=r.bbox[3]),
                                    text="",  # Will be OCR'd in promote_formulas
                                    confidence=r.confidence,
                                )
                            )

                if salvaged_text:
                    page_result.blocks.extend(salvaged_text)

                merged_blocks = merge_page_content(
                    page_result.blocks,
                    ocr_blocks,
                    table_blocks,
                    None,  # image_placeholders
                    layout_formulas,
                    page_result.needs_ocr,
                    getattr(config, "force_ocr", False),
                )
                page_result.blocks = merged_blocks
                page_result.classification = decision.page_class

                cache_store.write_page(page_result, key)

                t1_page = time.time()
                try:
                    import json

                    trace_record = {
                        "page": page_num,
                        "routing": decision.page_class.value if decision.page_class else None,
                        "run_ocr": run_ocr,
                        "run_structure": getattr(decision, "run_structure", False),
                        "run_vlm": run_vlm,
                        "latency_ms": int((t1_page - t0_page) * 1000),
                    }
                    with open(cache_dir / "traces.jsonl", "a", encoding="utf-8") as f:
                        f.write(json.dumps(trace_record) + "\n")
                except Exception as e:
                    logger.debug("Failed to write trace: %s", e)

                release_page_resources(images, ocr_blocks, table_blocks, collect=config.mode != "fast")
    finally:
        for eng in (shared_ocr_engine, shared_structure_extractor, shared_vlm):
            if eng is not None and hasattr(eng, "unload"):
                try:
                    eng.unload()
                except Exception as e:
                    logger.debug("Engine unload failed: %s", e)

    # Restrict to this document's keys: a user-provided shared cache_dir must
    # not leak pages from another PDF (or an older page limit).
    pages = cache_store.load_all_page_results(keys=page_keys)

    # Drop headers/footers (geometry + patterns + cross-page repeats)
    if getattr(config, "strip_headers_footers", True):
        from finreportparser.fusion.headers_footers import filter_document_headers_footers

        pages = filter_document_headers_footers(pages)

    # Second-pass table repair + re-gate on quality (covers resume + older caches)
    from finreportparser.fusion.table_quality import is_acceptable_table, score_table
    from finreportparser.fusion.table_repair import repair_table_gfm

    for page in pages:
        kept: list = []
        table_candidates: list = []
        seen_table_sigs: set[str] = set()
        for block in page.blocks:
            if block.type == BlockType.TABLE and block.text:
                if (block.metadata or {}).get("formula_table"):
                    # Accepted sparse formula table: keep its structure even
                    # though its numeric score is low.
                    kept.append(block)
                    continue
                repaired = repair_table_gfm(block.text)
                block.text = repaired.gfm
                meta = dict(block.metadata or {})
                if repaired.repaired:
                    meta["table_repair_actions"] = repaired.actions
                sc = score_table(block.text)
                meta["table_score"] = sc
                block.metadata = meta
                if not is_acceptable_table(block.text):
                    logger.debug(
                        "Dropping low-quality table on page %d score=%.2f",
                        page.page_num,
                        sc,
                    )
                    from finreportparser.pipeline.reconstruct import salvage_rejected_table_text

                    existing = "\n".join(b.text or "" for b in kept)
                    salvaged = salvage_rejected_table_text(block.text, existing)
                    if salvaged:
                        kept.append(
                            PageBlock(
                                type=BlockType.TEXT,
                                text=salvaged,
                                bbox=block.bbox,
                                metadata={"salvaged_table": True},
                            )
                        )
                    continue
                # Dedup near-identical tables on the same page (dual-panel echo)
                sig = re.sub(r"\s+", "", block.text)[:240]
                if sig in seen_table_sigs:
                    logger.debug("Dropping duplicate table on page %d", page.page_num)
                    continue
                seen_table_sigs.add(sig)
                table_candidates.append(block)
            else:
                kept.append(block)
        # When a page has many weak tables, keep top-scoring ones (noise control)
        table_candidates = stitch_adjacent_table_fragments(table_candidates)
        all_table_candidates = list(table_candidates)
        table_candidates = dedupe_contained_tables(table_candidates)
        from finreportparser.pipeline.reconstruct import salvage_dropped_table_headers

        kept.extend(salvage_dropped_table_headers(all_table_candidates, table_candidates))
        if len(table_candidates) > MAX_TABLES_PER_PAGE:
            table_candidates.sort(
                key=lambda b: float((b.metadata or {}).get("table_score") or 0.0),
                reverse=True,
            )
            table_candidates = table_candidates[:MAX_TABLES_PER_PAGE]
        kept.extend(table_candidates)
        page.blocks = kept
    recognizer = None
    if config.formula_backend in ("pix2text", "auto", "l1"):
        from finreportparser.ocr.formula_backend import get_formula_backend

        recognizer = get_formula_backend(config.formula_backend)

    def crop_callback(page_num: int, bbox: BBox) -> bytes:
        with open_pdf(pdf_path) as doc:
            page = doc[page_num - 1]
            from finreportparser.extract.pdf_images import render_page_region

            formula_edge = max(int(config.image_max_edge), 1024)
            return render_page_region(page, bbox, max_edge=formula_edge)

    from finreportparser.pipeline.reconstruct import MAX_FORMULA_OCR_QUALITY

    formula_limit = MAX_FORMULA_OCR_QUALITY if str(config.mode) == "max-quality" else 8
    pages = reconstruct_document_pages(
        pages,
        formula_backend=config.formula_backend,
        recognizer=recognizer,
        crop_callback=crop_callback,
        formula_ocr_limit=formula_limit if recognizer else 0,
    )
    pages = merge_continued_tables(pages)

    metadata = DocumentMetadata(source=str(pdf_path), mode=QualityMode(config.mode), title=stem)

    toc_entries = extract_toc(pdf_path)
    doc = DocumentResult(metadata=metadata, pages=pages, toc=toc_entries)

    metrics = []
    for page in pages:
        page_text = "\n\n".join(block.text for block in page.blocks if block.text)
        metrics.extend(extract_metrics(page_text, page_num=page.page_num))

        for block in page.blocks:
            if block.type == BlockType.TABLE and block.text:
                metrics.extend(extract_metrics_from_table(block.text, page_num=page.page_num))
    doc.metrics = metrics

    run_quality_checks(doc)

    return doc


def parse_pdf_to_files(
    pdf_path: Path | str,
    config: Config | None = None,
    *,
    out_dir: Path | str | None = None,
    resume: bool | None = None,
) -> tuple[Path, Path]:
    """Parse a PDF document and write the results to markdown and JSON files."""
    if config is None:
        config = load_config()

    if out_dir is None:
        out_dir = Path(config.out_dir)
    else:
        out_dir = Path(out_dir)

    doc = parse_pdf(pdf_path, config, out_dir=out_dir, resume=resume)

    return write_document(
        doc,
        out_dir=out_dir,
        stem=Path(pdf_path).stem,
        sidecar=config.sidecar,
        pdf_path=Path(pdf_path),
    )

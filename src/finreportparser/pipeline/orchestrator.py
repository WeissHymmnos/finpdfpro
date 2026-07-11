import logging
from pathlib import Path
from typing import Optional, Union, Tuple

from finreportparser.config import Config, load_config
from finreportparser.types import DocumentResult, DocumentMetadata, QualityMode, PageClass, PageBlock, BlockType, BBox
from finreportparser.extract.pdf_text import open_pdf, extract_page_text, EncryptedPdfError, CorruptPdfError
from finreportparser.extract.pdf_images import extract_page_images, render_full_page
from finreportparser.pipeline.page_router import route_page
from finreportparser.pipeline.reconstruct import merge_page_content, reconstruct_document_pages
from finreportparser.batch.cache import PageCacheStore, compute_pdf_content_hash, canonical_mode_flags, page_cache_key
from finreportparser.output import write_document
from finreportparser.utils.memory import release_page_resources

logger = logging.getLogger(__name__)

def ocr_lines_to_blocks(lines: list) -> list[PageBlock]:
    blocks = []
    for line in lines:
        bbox = None
        if line.bbox:
            xs = [p[0] for p in line.bbox]
            ys = [p[1] for p in line.bbox]
            bbox = BBox(x0=min(xs), y0=min(ys), x1=max(xs), y1=max(ys))
        blocks.append(PageBlock(type=BlockType.TEXT, text=line.text, confidence=line.confidence, bbox=bbox))
    return blocks

def recommended_workers(page_class: PageClass, max_workers: int) -> int:
    """Helper to recommend worker count based on page class.
    
    Note: Multi-process execution will be implemented in T28.
    """
    if page_class == PageClass.TABLE_CANDIDATE:
        return 1
    return min(2, max_workers)

def parse_pdf(
    pdf_path: Union[Path, str],
    config: Optional[Config] = None,
    *,
    out_dir: Optional[Union[Path, str]] = None,
    resume: Optional[bool] = None,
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
        config.image_max_edge
    )
    
    with open_pdf(pdf_path) as doc:
        for i, page in enumerate(doc):
            page_num = i + 1
            key = page_cache_key(pdf_hash, page_num, mode_flags)
            
            if resume and cache_store.is_cached(key):
                logger.debug(f"Skipping cached page {page_num}")
                continue
                
            page_result = extract_page_text(page, page_num)
            images = extract_page_images(page, page_num, max_edge=config.image_max_edge)
            
            decision = route_page(page_result, config.mode, images)
            
            ocr_blocks = None
            table_blocks = None
            
            if decision.run_ocr:
                try:
                    from finreportparser.ocr.paddle_ocr import PaddleOcrEngine
                    engine = PaddleOcrEngine()
                    try:
                        img_bytes = render_full_page(page, max_edge=config.image_max_edge)
                        lines = engine.predict(img_bytes)
                        ocr_blocks = ocr_lines_to_blocks(lines)
                    finally:
                        engine.unload()
                except ImportError as e:
                    if "not installed" not in str(e):
                        raise
                    logger.warning("PaddleOCR not available, skipping OCR")
                    
            if decision.run_structure:
                try:
                    from finreportparser.ocr.structure import PaddleStructureExtractor
                    extractor = PaddleStructureExtractor()
                    try:
                        img_bytes = render_full_page(page, max_edge=config.image_max_edge)
                        gfm = extractor.extract_table(img_bytes)
                        if gfm.strip():
                            table_blocks = [PageBlock(type=BlockType.TABLE, text=gfm)]
                    finally:
                        extractor.unload()
                except ImportError as e:
                    if "not installed" not in str(e):
                        raise
                    logger.warning("PaddleStructure not available, skipping structure extraction")
                    
            if decision.run_vlm:
                logger.debug("VLM extraction stubbed")
                
            merged_blocks = merge_page_content(
                page_result.blocks, 
                ocr_blocks, 
                table_blocks, 
                None, # image_placeholders
                page_result.needs_ocr
            )
            
            page_result.blocks = merged_blocks
            page_result.classification = decision.page_class
            
            cache_store.write_page(page_result, key)
            
            release_page_resources(images, ocr_blocks, table_blocks)
            
    pages = cache_store.load_all_page_results()
    pages = reconstruct_document_pages(pages)
    
    metadata = DocumentMetadata(
        source=str(pdf_path),
        mode=QualityMode(config.mode),
        title=stem
    )
    
    return DocumentResult(metadata=metadata, pages=pages)

def parse_pdf_to_files(
    pdf_path: Union[Path, str],
    config: Optional[Config] = None,
    *,
    out_dir: Optional[Union[Path, str]] = None,
    resume: Optional[bool] = None,
) -> Tuple[Path, Path]:
    """Parse a PDF document and write the results to markdown and JSON files."""
    if config is None:
        config = load_config()
        
    if out_dir is None:
        out_dir = Path(config.out_dir)
    else:
        out_dir = Path(out_dir)
        
    doc = parse_pdf(pdf_path, config, out_dir=out_dir, resume=resume)
    
    return write_document(doc, out_dir=out_dir, stem=Path(pdf_path).stem, sidecar=config.sidecar, pdf_path=Path(pdf_path))

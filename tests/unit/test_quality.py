import logging
from finreportparser.types import DocumentResult, DocumentMetadata, QualityMode, PageResult, PageBlock, BlockType
from finreportparser.fusion.quality import reprocess_low_conf, run_quality_checks

def create_dummy_doc(blocks_data):
    pages = []
    for page_idx, page_blocks in enumerate(blocks_data):
        blocks = []
        for text, conf in page_blocks:
            blocks.append(PageBlock(type=BlockType.TEXT, text=text, confidence=conf))
        pages.append(PageResult(page_num=page_idx + 1, blocks=blocks))

    return DocumentResult(
        metadata=DocumentMetadata(source="test", mode=QualityMode.FAST),
        pages=pages
    )

def test_reprocess_low_conf_with_ocr_fn():
    doc = create_dummy_doc([
        [("high conf", 0.9), ("low conf 1", 0.7)],
        [("low conf 2", 0.5), ("high conf 2", 0.95)]
    ])

    def mock_ocr(text):
        return text + " fixed"

    reprocessed_doc = reprocess_low_conf(doc, ocr_fn=mock_ocr)

    blocks = [b for p in reprocessed_doc.pages for b in p.blocks]

    assert blocks[0].text == "high conf"
    assert blocks[1].text == "low conf 1 fixed"
    assert blocks[1].metadata["reprocessed"] is True

    assert blocks[2].text == "low conf 2 fixed"
    assert blocks[2].metadata["reprocessed"] is True

    assert blocks[3].text == "high conf 2"

def test_reprocess_low_conf_max_one_iteration():
    doc = create_dummy_doc([
        [("low conf", 0.6)]
    ])

    call_count = 0
    def mock_ocr(text):
        nonlocal call_count
        call_count += 1
        return text + " fixed"

    # First pass
    doc = reprocess_low_conf(doc, ocr_fn=mock_ocr)
    assert call_count == 1

    # Second pass should not call mock_ocr again
    doc = reprocess_low_conf(doc, ocr_fn=mock_ocr)
    assert call_count == 1

def test_reprocess_low_conf_no_paddleocr(monkeypatch, caplog):
    # Mock importlib.util.find_spec to return None for paddleocr,
    # and ensure paddleocr is not in sys.modules for the duration of the test.
    import importlib.util
    import sys

    real_find_spec = importlib.util.find_spec

    def mock_find_spec(name, *args, **kwargs):
        if name == 'paddleocr':
            return None
        return real_find_spec(name, *args, **kwargs)

    monkeypatch.setattr(importlib.util, 'find_spec', mock_find_spec)

    # Ensure paddleocr is not in sys.modules (pop and restore if present)
    saved_paddleocr = sys.modules.pop('paddleocr', None)
    try:
        doc = create_dummy_doc([
            [("low conf", 0.6)]
        ])

        with caplog.at_level(logging.WARNING):
            doc = reprocess_low_conf(doc)

        assert "PaddleOCR not available, skipping OCR reprocess" in caplog.text
        assert doc.pages[0].blocks[0].text == "low conf"
        assert doc.pages[0].blocks[0].metadata is None
    finally:
        if saved_paddleocr is not None:
            sys.modules['paddleocr'] = saved_paddleocr

def test_run_quality_checks_triggers_reprocess():
    # Create doc with 11 low conf blocks
    blocks_data = [[(f"low conf {i}", 0.5)] for i in range(11)]
    doc = create_dummy_doc(blocks_data)

    for p in doc.pages:
        for b in p.blocks:
            b.text = "  " + b.text + "  "

    import sys
    from unittest.mock import MagicMock
    sys.modules['paddleocr'] = MagicMock()

    quality_dict = run_quality_checks(doc)

    assert quality_dict["low_conf_count"] == 11

    for p in doc.pages:
        for b in p.blocks:
            assert not b.text.startswith("  ")
            assert b.metadata["reprocessed"] is True

    del sys.modules['paddleocr']

def test_run_quality_checks_no_reprocess_if_under_threshold():
    # Create doc with 10 low conf blocks (threshold is > 10)
    blocks_data = [[(f"low conf {i}", 0.5)] for i in range(10)]
    doc = create_dummy_doc(blocks_data)

    for p in doc.pages:
        for b in p.blocks:
            b.text = "  " + b.text + "  "

    quality_dict = run_quality_checks(doc)

    assert quality_dict["low_conf_count"] == 10

    for p in doc.pages:
        for b in p.blocks:
            assert b.text.startswith("  ")
            assert b.metadata is None

"""MinerU-style parse method selection."""

from finreportparser.pipeline.method_select import page_wants_ocr, select_document_method
from finreportparser.types import BlockType, PageBlock, PageResult


def _page(chars: int, *, needs_ocr: bool = False) -> PageResult:
    text = "字" * chars if chars else ""
    return PageResult(
        page_num=1,
        needs_ocr=needs_ocr,
        blocks=[PageBlock(type=BlockType.TEXT, text=text)] if text else [],
    )


def test_force_txt_ocr():
    assert select_document_method([_page(100)], configured="txt") == "txt"
    assert select_document_method([_page(0, needs_ocr=True)], configured="ocr") == "ocr"


def test_auto_prefers_ocr_when_mostly_empty():
    pages = [_page(0), _page(5), _page(0)]
    assert select_document_method(pages, configured="auto") == "ocr"


def test_auto_prefers_txt_when_rich():
    pages = [_page(200), _page(150), _page(100)]
    assert select_document_method(pages, configured="auto") == "txt"


def test_page_wants_ocr_respects_method():
    p = _page(200, needs_ocr=False)
    assert page_wants_ocr(p, method="txt") is False
    assert page_wants_ocr(p, method="ocr", allow_ocr=True) is True
    assert page_wants_ocr(p, method="ocr", allow_ocr=False) is False

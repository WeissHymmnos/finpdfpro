import pytest
from unittest.mock import patch, MagicMock
from finreportparser.ocr.structure import PaddleStructureExtractor

def test_paddle_structure_import_error():
    with patch.dict('sys.modules', {'paddleocr': None}):
        with pytest.raises(ImportError, match="PaddleOCR structure components are not installed"):
            extractor = PaddleStructureExtractor()
            extractor._ensure_engine()

def test_paddle_structure_unload():
    with patch('finreportparser.ocr.structure.PaddleStructureExtractor._ensure_engine'):
        extractor = PaddleStructureExtractor()
        extractor._engine = MagicMock()
        extractor.unload()
        assert extractor._engine is None

def test_html_table_to_gfm():
    with patch('finreportparser.ocr.structure.PaddleStructureExtractor._ensure_engine'):
        extractor = PaddleStructureExtractor()

        html = """
        <html><body>
        <table>
            <tr><td>Header 1</td><td>Header 2</td></tr>
            <tr><td>Row 1, Cell 1</td><td>Row 1, Cell 2</td></tr>
            <tr><td>Row 2, Cell 1</td><td>Row 2, Cell 2</td></tr>
        </table>
        </body></html>
        """

        gfm = extractor._html_table_to_gfm(html)
        expected = (
            "| Header 1 | Header 2 |\n"
            "| --- | --- |\n"
            "| Row 1, Cell 1 | Row 1, Cell 2 |\n"
            "| Row 2, Cell 1 | Row 2, Cell 2 |"
        )
        assert gfm == expected

def test_html_table_to_gfm_with_tags_and_newlines():
    with patch('finreportparser.ocr.structure.PaddleStructureExtractor._ensure_engine'):
        extractor = PaddleStructureExtractor()

        html = """
        <table>
            <tr><th><b>Header 1</b></th><th>Header<br>2</th></tr>
            <tr><td>Row 1, <span>Cell 1</span></td><td>Row 1,\nCell 2</td></tr>
        </table>
        """

        gfm = extractor._html_table_to_gfm(html)
        expected = (
            "| Header 1 | Header 2 |\n"
            "| --- | --- |\n"
            "| Row 1, Cell 1 | Row 1, Cell 2 |"
        )
        assert gfm == expected

def test_html_table_to_gfm_with_pipes():
    with patch('finreportparser.ocr.structure.PaddleStructureExtractor._ensure_engine'):
        extractor = PaddleStructureExtractor()

        html = """
        <table>
            <tr><td>Header | 1</td></tr>
            <tr><td>Row | 1</td></tr>
        </table>
        """

        gfm = extractor._html_table_to_gfm(html)
        expected = (
            "| Header \\| 1 |\n"
            "| --- |\n"
            "| Row \\| 1 |"
        )
        assert gfm == expected

@pytest.mark.paddle
def test_paddle_structure_real_extraction():
    try:
        import paddleocr  # noqa: F401
    except Exception as e:
        pytest.skip(f"paddleocr unavailable: {e}")

    try:
        from paddleocr import PPStructure  # noqa: F401
    except Exception as e:
        pytest.skip(f"PPStructure unavailable: {e}")

    extractor = PaddleStructureExtractor()
    assert extractor._engine is not None
    extractor.unload()

def test_html_table_to_gfm_colspan():
    with patch('finreportparser.ocr.structure.PaddleStructureExtractor._ensure_engine'):
        extractor = PaddleStructureExtractor()
        html = """
        <table>
          <tr>
            <th colspan="2">Header 1</th>
            <th>Header 2</th>
          </tr>
          <tr>
            <td>Cell 1</td>
            <td>Cell 2</td>
            <td>Cell 3</td>
          </tr>
        </table>
        """
        gfm = extractor._html_table_to_gfm(html)
        expected = (
            "| Header 1 |  | Header 2 |\n"
            "| --- | --- | --- |\n"
            "| Cell 1 | Cell 2 | Cell 3 |"
        )
        assert gfm == expected

def test_html_table_to_gfm_rowspan():
    with patch('finreportparser.ocr.structure.PaddleStructureExtractor._ensure_engine'):
        extractor = PaddleStructureExtractor()
        html = """
        <table>
          <tr>
            <th>Header 1</th>
            <th>Header 2</th>
          </tr>
          <tr>
            <td rowspan="2">Row 1</td>
            <td>Cell 1</td>
          </tr>
          <tr>
            <td>Cell 2</td>
          </tr>
        </table>
        """
        gfm = extractor._html_table_to_gfm(html)
        expected = (
            "| Header 1 | Header 2 |\n"
            "| --- | --- |\n"
            "| Row 1 | Cell 1 |\n"
            "|  | Cell 2 |"
        )
        assert gfm == expected

def test_html_table_to_gfm_complex():
    with patch('finreportparser.ocr.structure.PaddleStructureExtractor._ensure_engine'):
        extractor = PaddleStructureExtractor()
        html = """
        <table>
          <tr>
            <th rowspan="2">Header 1</th>
            <th colspan="2">Header 2</th>
          </tr>
          <tr>
            <th>Sub 1</th>
            <th>Sub 2</th>
          </tr>
          <tr>
            <td>Row 1</td>
            <td>Cell 1</td>
            <td>Cell 2</td>
          </tr>
        </table>
        """
        gfm = extractor._html_table_to_gfm(html)
        expected = (
            "| Header 1 | Header 2 |  |\n"
            "| --- | --- | --- |\n"
            "|  | Sub 1 | Sub 2 |\n"
            "| Row 1 | Cell 1 | Cell 2 |"
        )
        assert gfm == expected

def test_html_table_to_gfm_empty():
    with patch('finreportparser.ocr.structure.PaddleStructureExtractor._ensure_engine'):
        extractor = PaddleStructureExtractor()
        assert extractor._html_table_to_gfm("") == ""
        assert extractor._html_table_to_gfm("<table></table>") == ""

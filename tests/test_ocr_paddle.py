import pytest
import sys
from unittest.mock import patch

from finreportparser.ocr.paddle_ocr import PaddleOcrEngine

def test_paddle_missing_error():
    with patch.dict(sys.modules, {'paddleocr': None}):
        with pytest.raises(ImportError) as exc_info:
            PaddleOcrEngine()
        
        assert "PaddleOCR is not installed" in str(exc_info.value)
        assert "paddlepaddle==3.2.0" in str(exc_info.value)

@pytest.mark.paddle
def test_paddle_ocr_real():
    try:
        import paddleocr
    except ImportError:
        pytest.skip("PaddleOCR not installed")
        
    engine = PaddleOcrEngine()
    assert engine._engine is not None
    engine.unload()
    assert engine._engine is None

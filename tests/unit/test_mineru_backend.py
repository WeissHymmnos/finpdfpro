import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path
from PIL import Image
import subprocess

from finreportparser.ocr.mineru_backend import MinerUTableExtractor

@pytest.fixture
def mock_shutil_which():
    with patch("finreportparser.ocr.mineru_backend.shutil.which") as mock_which:
        mock_which.return_value = "/usr/bin/magic-pdf"
        yield mock_which

def test_mineru_init_missing_binary():
    with patch("finreportparser.ocr.mineru_backend.shutil.which", return_value=None):
        with pytest.raises(RuntimeError, match="MinerU \\(magic-pdf\\) is not installed"):
            MinerUTableExtractor()

def test_mineru_extract_table_success(mock_shutil_which, tmp_path):
    extractor = MinerUTableExtractor()
    
    img = Image.new("RGB", (100, 100), color="white")
    
    def mock_subprocess_run(*args, **kwargs):
        out_dir = Path(args[0][4])
        out_dir.mkdir(parents=True, exist_ok=True)
        md_file = out_dir / "output.md"
        md_file.write_text("| Col1 | Col2 |\n|---|---|\n| Val1 | Val2 |")
        return MagicMock(returncode=0)
        
    with patch("finreportparser.ocr.mineru_backend.subprocess.run", side_effect=mock_subprocess_run):
        result = extractor.extract_table(img)
        
    assert "| Col1 | Col2 |" in result
    assert "| Val1 | Val2 |" in result

def test_mineru_extract_table_failure(mock_shutil_which):
    extractor = MinerUTableExtractor()
    img = Image.new("RGB", (100, 100), color="white")
    
    with patch(
        "finreportparser.ocr.mineru_backend.subprocess.run",
        side_effect=subprocess.CalledProcessError(1, "magic-pdf", stderr="Some error"),
    ):
        with pytest.raises(RuntimeError, match="MinerU failed: Some error"):
            extractor.extract_table(img)

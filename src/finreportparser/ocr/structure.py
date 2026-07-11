"""
PaddleOCR Structure extraction module.
Note: This module assumes a single-worker environment due to high RAM usage (~9GB).
"""
import gc
import io
import re
from pathlib import Path
from typing import Union
from PIL import Image
import numpy as np

from finreportparser.ocr.base import BaseTableExtractor

class PaddleStructureExtractor(BaseTableExtractor):
    estimated_ram_gb: float = 9.0

    def __init__(self, lang: str = "ch", cpu_threads: int = 4):
        self.lang = lang
        self.cpu_threads = cpu_threads
        self._engine = None
        self._ensure_engine()

    def _ensure_engine(self):
        if self._engine is not None:
            return

        try:
            from paddleocr import PPStructure
            try:
                from paddleocr import PPStructureV3
                EngineClass = PPStructureV3
            except ImportError:
                EngineClass = PPStructure
        except ImportError as e:
            raise ImportError(
                "PaddleOCR structure components are not installed. Please install using:\n"
                "uv pip install paddlepaddle==3.2.0 paddleocr[doc-parser]\n"
                "Note: Use CPU version for ThinkPad compatibility."
            ) from e

        self._engine = EngineClass(
            show_log=False,
            image_orientation=True,
            use_gpu=False,
            cpu_threads=self.cpu_threads,
            lang=self.lang,
            layout=False,
        )

    def extract_table(self, image: Union[bytes, Path, Image.Image]) -> str:
        self._ensure_engine()

        img_input = image
        if isinstance(image, Path):
            img_input = str(image)
        elif isinstance(image, Image.Image):
            img_input = np.array(image.convert('RGB'))
        elif isinstance(image, bytes):
            img = Image.open(io.BytesIO(image)).convert('RGB')
            img_input = np.array(img)

        result = self._engine(img_input)
        
        html_tables = []
        for region in result:
            if region.get('type') == 'table':
                res = region.get('res', {})
                if 'html' in res:
                    html_tables.append(res['html'])
        
        if not html_tables:
            return ""
            
        return self._html_table_to_gfm(html_tables[0])

    def _html_table_to_gfm(self, html: str) -> str:
        tr_pattern = re.compile(r'<tr.*?>(.*?)</tr>', re.IGNORECASE | re.DOTALL)
        td_pattern = re.compile(r'<t[dh].*?>(.*?)</t[dh]>', re.IGNORECASE | re.DOTALL)
        
        rows = tr_pattern.findall(html)
        if not rows:
            return ""
            
        markdown_lines = []
        for i, row in enumerate(rows):
            cells = td_pattern.findall(row)
            cleaned_cells = []
            for cell in cells:
                cell_text = re.sub(r'<br\s*/?>', ' ', cell, flags=re.IGNORECASE)
                cell_text = re.sub(r'<[^>]+>', '', cell_text)
                cell_text = re.sub(r'\s+', ' ', cell_text).strip()
                cell_text = cell_text.replace('|', '\\|')
                cleaned_cells.append(cell_text)
                
            line = "| " + " | ".join(cleaned_cells) + " |"
            markdown_lines.append(line)
            
            if i == 0:
                separator = "| " + " | ".join(["---"] * len(cleaned_cells)) + " |"
                markdown_lines.append(separator)
                
        return "\n".join(markdown_lines)

    def unload(self) -> None:
        self._engine = None
        gc.collect()

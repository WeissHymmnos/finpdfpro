# issues.md

## T0 Baseline Capture (2026-07-12)

### PaddleOCR/PaddlePaddle Missing (KNOWN, OPTIONAL)
- PaddlePaddle CPU and paddleocr package NOT installed in current environment
- Impact: balanced/max-quality mode degrades to text-only (no OCR, no table structure extraction)
- Pipeline handles this gracefully — no crash, no exception, just warning logs
- Install command (optional, NOT core dep):
    uv pip install paddlepaddle==3.2.0 -i https://www.paddlepaddle.org.cn/packages/stable/cpu/
    uv pip install paddleocr
- Decision: Do NOT make Paddle a core dependency. Document as optional extra.
- If balanced mode table extraction is needed in future tasks, Paddle must be installed first.

### PDF #8 Performance Outlier
- 招商证券_事件驱动周报2016年第17周.pdf: 0.7442 s/page vs 0.0585 mean (12.7x slower)
- Only 4 pages, 92 text blocks, 3726 chars — small PDF but slow parse
- Likely has embedded images or complex structure causing PyMuPDF slowdown
- Not a blocker; just noted for future performance analysis

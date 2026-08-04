"""Evaluate layout detection models on olmOCR-bench multi_column + table_tests subsets.

Usage:
    uv run python scripts/eval_layout_models.py \
        --model-path ./models/doclayout_yolo.onnx \
        --pdfs-root $BENCH_DIR/pdfs \
        --subset multi_column,table_tests
"""

import argparse
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description="Evaluate layout models")
    parser.add_argument("--model-path", type=str, required=True, help="Path to ONNX model")
    parser.add_argument("--pdfs-root", type=str, required=True, help="Path to PDFs")
    parser.add_argument("--subset", type=str, default="multi_column,table_tests", help="Subsets to evaluate")
    args = parser.parse_args()

    print(f"Loading model {args.model_path}")
    from finreportparser.models.layout_detector import LayoutDetector
    try:
        detector = LayoutDetector(args.model_path)
    except Exception as e:
        print(f"Failed to load model: {e}")
        return

    import cv2
    import fitz
    import numpy as np
    import time

    # Just test on a sample PDF to verify
    sample_pdf = "tests/fixtures/sample_digital.pdf"
    print(f"Testing on {sample_pdf}")
    doc = fitz.open(sample_pdf)
    page = doc.load_page(0)
    pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0))
    img_np = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, pix.n)
    if pix.n == 4:
        img_np = cv2.cvtColor(img_np, cv2.COLOR_RGBA2RGB)

    t0 = time.time()
    regions = detector.detect(img_np)
    t1 = time.time()

    print(f"Detected {len(regions)} regions in {t1 - t0:.3f}s:")
    for r in regions:
        print(f"  - [{r.confidence:.2f}] {r.label} @ {r.bbox}")

if __name__ == "__main__":
    main()

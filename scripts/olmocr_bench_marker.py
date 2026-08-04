"""Run Marker v2 on olmOCR-bench and output candidate Markdown files.

Usage:
    uv run python scripts/olmocr_bench_marker.py \
        --pdfs-root $BENCH_DIR/pdfs \
        --pdf-list $BENCH_DIR/pdf_list.txt \
        --out $BENCH_DIR/candidates/marker_balanced \
        --mode balanced
"""
import argparse
import subprocess
import sys
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description="Run Marker v2 on olmOCR-bench")
    parser.add_argument("--pdfs-root", type=str, required=True, help="Directory containing bench PDFs")
    parser.add_argument("--pdf-list", type=str, required=True, help="Text file with list of relative PDF paths")
    parser.add_argument("--out", type=str, required=True, help="Output directory for markdowns")
    parser.add_argument("--mode", type=str, default="balanced", help="Marker mode (lite|balanced)")
    args = parser.parse_args()

    pdfs_root = Path(args.pdfs_root)
    pdf_list = Path(args.pdf_list)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    if not pdf_list.exists():
        print(f"Error: {pdf_list} not found.", file=sys.stderr)
        sys.exit(1)

    pdfs = [p.strip() for p in pdf_list.read_text().splitlines() if p.strip()]

    print(f"Found {len(pdfs)} PDFs to process with Marker v2 ({args.mode} mode)")

    for idx, pdf_rel in enumerate(pdfs):
        pdf_path = pdfs_root / pdf_rel
        if not pdf_path.exists():
            print(f"[{idx+1}/{len(pdfs)}] Warning: PDF {pdf_path} not found. Skipping.", file=sys.stderr)
            continue

        print(f"[{idx+1}/{len(pdfs)}] Processing {pdf_rel} ...")
        # Ensure we output to a specific subdirectory to avoid clutter
        stem = Path(pdf_rel).stem
        pdf_out_dir = out_dir / stem
        pdf_out_dir.mkdir(exist_ok=True)

        # We assume marker_single is in the environment
        cmd = [
            "marker_single",
            str(pdf_path),
            "--output_dir", str(pdf_out_dir),
            "--output_format", "markdown"
        ]

        try:
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print(f"  -> Success")
        except subprocess.CalledProcessError as e:
            print(f"  -> Failed: {e}", file=sys.stderr)

if __name__ == "__main__":
    main()

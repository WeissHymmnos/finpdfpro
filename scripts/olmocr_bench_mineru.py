"""Run MinerU on olmOCR-bench and output candidate Markdown files.

Usage:
    uv run python scripts/olmocr_bench_mineru.py \
        --pdfs-root $BENCH_DIR/pdfs \
        --pdf-list $BENCH_DIR/pdf_list.txt \
        --out $BENCH_DIR/candidates/mineru
"""
import argparse
import subprocess
import sys
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description="Run MinerU on olmOCR-bench")
    parser.add_argument("--pdfs-root", type=str, required=True, help="Directory containing bench PDFs")
    parser.add_argument("--pdf-list", type=str, required=True, help="Text file with list of relative PDF paths")
    parser.add_argument("--out", type=str, required=True, help="Output directory for markdowns")
    args = parser.parse_args()

    pdfs_root = Path(args.pdfs_root)
    pdf_list = Path(args.pdf_list)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    if not pdf_list.exists():
        print(f"Error: {pdf_list} not found.", file=sys.stderr)
        sys.exit(1)

    pdfs = [p.strip() for p in pdf_list.read_text().splitlines() if p.strip()]

    print(f"Found {len(pdfs)} PDFs to process with MinerU")

    for idx, pdf_rel in enumerate(pdfs):
        pdf_path = pdfs_root / pdf_rel
        if not pdf_path.exists():
            print(f"[{idx+1}/{len(pdfs)}] Warning: PDF {pdf_path} not found. Skipping.", file=sys.stderr)
            continue

        print(f"[{idx+1}/{len(pdfs)}] Processing {pdf_rel} ...")

        # magic-pdf is the CLI for MinerU
        cmd = [
            "magic-pdf",
            "pdf-command",
            "--pdf", str(pdf_path),
            "--inside_model", "true",
            "--output", str(out_dir)
        ]

        try:
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print(f"  -> Success")
        except subprocess.CalledProcessError as e:
            print(f"  -> Failed: {e}", file=sys.stderr)

if __name__ == "__main__":
    main()

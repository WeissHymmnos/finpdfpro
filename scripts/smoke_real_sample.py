#!/usr/bin/env python3
import os
import sys
from pathlib import Path
import subprocess

def main():
    sample_dir_env = os.environ.get("FINREPORTPARSER_SAMPLE_DIR")
    repo_root = Path(__file__).resolve().parent.parent
    default_dir = repo_root / "tests/fixtures/broker"
    
    sample_dir = Path(sample_dir_env) if sample_dir_env else default_dir
    
    if not sample_dir.exists() or not sample_dir.is_dir():
        print(f"SKIP: Sample directory not found: {sample_dir}")
        print("Help: Please set the FINREPORTPARSER_SAMPLE_DIR environment variable to a directory containing PDF files,")
        print("or ensure tests/fixtures/broker/ exists and contains PDF files.")
        sys.exit(0)
        
    pdf_files = list(sample_dir.rglob("*.pdf"))
    if not pdf_files:
        print(f"SKIP: No PDF files found in {sample_dir}")
        print("Help: Please set the FINREPORTPARSER_SAMPLE_DIR environment variable to a directory containing PDF files,")
        print("or ensure tests/fixtures/broker/ exists and contains PDF files.")
        sys.exit(0)
        
    small_pdfs = [p for p in pdf_files if p.stat().st_size < 1024 * 1024]
    if not small_pdfs:
        target_pdf = pdf_files[0]
    else:
        target_pdf = small_pdfs[0]
        
    print(f"Selected PDF for smoke test: {target_pdf}")
    
    out_dir = Path("smoke_output")
    out_dir.mkdir(exist_ok=True)
    
    cmd = [
        "uv", "run", "finreportparser", "parse",
        str(target_pdf),
        "--mode", "fast",
        "--out", str(out_dir)
    ]
    
    print(f"Running: {' '.join(cmd)}")
    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError as e:
        print(f"FAIL: finreportparser failed with exit code {e.returncode}")
        sys.exit(1)
        
    md_file = out_dir / target_pdf.stem / f"{target_pdf.stem}.md"
    if not md_file.exists():
        print(f"FAIL: Markdown file not generated at {md_file}")
        sys.exit(1)
        
    if md_file.stat().st_size == 0:
        print(f"FAIL: Markdown file is empty: {md_file}")
        sys.exit(1)
        
    print(f"SUCCESS: Generated markdown file size: {md_file.stat().st_size} bytes")
    sys.exit(0)

if __name__ == "__main__":
    main()

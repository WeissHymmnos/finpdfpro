import multiprocessing
import concurrent.futures
from pathlib import Path
from typing import List, Tuple, Optional

from finreportparser.config import Config
from finreportparser.types import PageClass
from finreportparser.pipeline.orchestrator import parse_pdf_to_files
from finreportparser.extract.pdf_text import EncryptedPdfError, CorruptPdfError
from finreportparser.utils.memory import enforce_memory_matrix

def _process_single_pdf(pdf_path: Path, config: Config, out_dir: Optional[str], resume: bool) -> Tuple[Path, bool, Optional[str], Optional[str], Optional[str]]:
    try:
        md_path, json_path = parse_pdf_to_files(
            pdf_path, config, out_dir=out_dir, resume=resume
        )
        return (pdf_path, True, str(md_path), str(json_path), None)
    except (EncryptedPdfError, CorruptPdfError) as e:
        return (pdf_path, False, None, None, f"SKIP: {e}")
    except Exception as e:
        return (pdf_path, False, None, None, f"FAIL: {e}")

def run_batch(dir_path: Path, config: Config, out_dir: Optional[str] = None, resume: bool = True) -> Tuple[int, int]:
    pdf_files = sorted(dir_path.glob("*.pdf"))
    if not pdf_files:
        print(f"No PDF files found in {dir_path}")
        return 0, 0

    print(f"Found {len(pdf_files)} PDF(s) in {dir_path}")

    workers = enforce_memory_matrix(
        PageClass.MIXED,
        config.workers,
        table_backend=config.table_backend,
    )

    success = 0
    failed = 0

    if workers <= 1:
        for pdf in pdf_files:
            print(f"\n--- {pdf.name} ---")
            _, is_success, md_path, json_path, err_msg = _process_single_pdf(pdf, config, out_dir, resume)
            if is_success:
                print(f"  markdown: {md_path}")
                print(f"  json:     {json_path}")
                success += 1
            else:
                print(f"  {err_msg}")
                failed += 1
    else:
        ctx = multiprocessing.get_context("spawn")
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers, mp_context=ctx) as executor:
            futures = {
                executor.submit(_process_single_pdf, pdf, config, out_dir, resume): pdf
                for pdf in pdf_files
            }
            
            for future in concurrent.futures.as_completed(futures):
                pdf = futures[future]
                print(f"\n--- {pdf.name} ---")
                try:
                    _, is_success, md_path, json_path, err_msg = future.result()
                    if is_success:
                        print(f"  markdown: {md_path}")
                        print(f"  json:     {json_path}")
                        success += 1
                    else:
                        print(f"  {err_msg}")
                        failed += 1
                except Exception as e:
                    print(f"  FAIL: {e}")
                    failed += 1

    return success, failed

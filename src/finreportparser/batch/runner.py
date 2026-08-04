import concurrent.futures
import logging
import multiprocessing
from pathlib import Path

from finreportparser.config import Config
from finreportparser.extract.pdf_text import CorruptPdfError, EncryptedPdfError
from finreportparser.pipeline.orchestrator import parse_pdf_to_files
from finreportparser.types import PageClass
from finreportparser.utils.memory import enforce_memory_matrix

logger = logging.getLogger(__name__)


def _process_single_pdf(
    pdf_path: Path, config: Config, out_dir: str | None, resume: bool
) -> tuple[Path, bool, str | None, str | None, str | None]:
    try:
        md_path, json_path = parse_pdf_to_files(pdf_path, config, out_dir=out_dir, resume=resume)
        return (pdf_path, True, str(md_path), str(json_path), None)
    except (EncryptedPdfError, CorruptPdfError) as e:
        return (pdf_path, False, None, None, f"SKIP: {e}")
    except Exception as e:
        return (pdf_path, False, None, None, f"FAIL: {e}")


def run_batch(dir_path: Path, config: Config, out_dir: str | None = None, resume: bool = True) -> tuple[int, int]:
    pdf_files = sorted(dir_path.glob("*.pdf"))
    if not pdf_files:
        logger.info("No PDF files found in %s", dir_path)
        return 0, 0

    logger.info("Found %d PDF(s) in %s", len(pdf_files), dir_path)

    server_proc = None
    if getattr(config, "inference_mode", "inline") == "server":
        import os
        from finreportparser.serve.server import InferenceServer

        socket_path = Path(config.cache_dir or "/tmp") / f"finreportparser-{os.getpid()}.sock"
        config = config.model_copy(update={"inference_socket": str(socket_path)})
        server = InferenceServer(socket_path, config)
        server_proc = multiprocessing.Process(target=server.serve_forever, daemon=True)
        server_proc.start()

    try:
        workers = config.workers if getattr(config, "inference_mode", "inline") == "server" else enforce_memory_matrix(
            PageClass.MIXED,
            config.workers,
            table_backend=config.table_backend,
        )

        success = 0
        failed = 0

        if workers <= 1:
            for pdf in pdf_files:
                logger.info("--- %s ---", pdf.name)
                _, is_success, md_path, json_path, err_msg = _process_single_pdf(pdf, config, out_dir, resume)
                if is_success:
                    logger.info("  markdown: %s", md_path)
                    logger.info("  json:     %s", json_path)
                    success += 1
                else:
                    logger.info("  %s", err_msg)
                    failed += 1
        else:
            ctx = multiprocessing.get_context("spawn")
            with concurrent.futures.ProcessPoolExecutor(max_workers=workers, mp_context=ctx) as executor:
                futures = {executor.submit(_process_single_pdf, pdf, config, out_dir, resume): pdf for pdf in pdf_files}

                for future in concurrent.futures.as_completed(futures):
                    pdf = futures[future]
                    logger.info("--- %s ---", pdf.name)
                    try:
                        _, is_success, md_path, json_path, err_msg = future.result()
                        if is_success:
                            logger.info("  markdown: %s", md_path)
                            logger.info("  json:     %s", json_path)
                            success += 1
                        else:
                            logger.info("  %s", err_msg)
                            failed += 1
                    except Exception as e:
                        logger.error("  FAIL: %s", e)
                        failed += 1

    finally:
        if server_proc:
            server_proc.terminate()
            server_proc.join(timeout=5)

    return success, failed

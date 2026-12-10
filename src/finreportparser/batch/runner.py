import concurrent.futures
import logging
import multiprocessing
import tempfile
import time
from multiprocessing.process import BaseProcess
from multiprocessing.synchronize import Event
from pathlib import Path

from finreportparser.config import Config
from finreportparser.extract.pdf_text import CorruptPdfError, EncryptedPdfError
from finreportparser.pipeline.orchestrator import parse_pdf_to_files
from finreportparser.types import PageClass
from finreportparser.utils.memory import enforce_memory_matrix

logger = logging.getLogger(__name__)


def _serve_inference(socket_path: Path, config: Config, ready: Event) -> None:
    # Construct the server in the child: its thread lock cannot be pickled by
    # multiprocessing's spawn start method.
    from finreportparser.serve.server import InferenceServer

    InferenceServer(socket_path, config).serve_forever(ready_event=ready)


def _wait_for_server(server_proc: BaseProcess, ready: Event, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    while not ready.wait(timeout=0.1):
        if not server_proc.is_alive():
            raise RuntimeError(f"Inference server exited before becoming ready (exit code {server_proc.exitcode})")
        if time.monotonic() >= deadline:
            raise TimeoutError("Inference server did not become ready within the startup timeout")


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


def run_batch(
    dir_path: Path, config: Config, out_dir: str | None = None, resume: bool | None = None
) -> tuple[int, int]:
    pdf_files = sorted(
        path
        for path in dir_path.iterdir()
        if path.is_file() and path.suffix.lower() == ".pdf" and not path.name.startswith(".")
    )
    if not pdf_files:
        logger.info("No PDF files found in %s", dir_path)
        return 0, 0

    logger.info("Found %d PDF(s) in %s", len(pdf_files), dir_path)
    if resume is None:
        resume = config.resume

    server_proc = None
    socket_dir = None
    try:
        if config.inference_mode == "server":
            # A private, short path avoids collisions between concurrent runs
            # and the Unix-domain socket path limit in deeply nested caches.
            socket_dir = tempfile.TemporaryDirectory(prefix="finreportparser-")
            socket_path = Path(socket_dir.name) / "inference.sock"
            config = config.model_copy(update={"inference_socket": str(socket_path)})
            ctx = multiprocessing.get_context("spawn")
            ready = ctx.Event()
            server_proc = ctx.Process(target=_serve_inference, args=(socket_path, config, ready), daemon=True)
            server_proc.start()
            _wait_for_server(server_proc, ready)

        workers = (
            config.workers
            if getattr(config, "inference_mode", "inline") == "server"
            else enforce_memory_matrix(
                PageClass.MIXED,
                config.workers,
                table_backend=config.table_backend,
            )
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
        if server_proc is not None and server_proc.pid is not None:
            if server_proc.is_alive():
                server_proc.terminate()
            server_proc.join(timeout=5)
            if server_proc.is_alive():
                server_proc.kill()
                server_proc.join(timeout=5)
        if socket_dir is not None:
            socket_dir.cleanup()

    return success, failed

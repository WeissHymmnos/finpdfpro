"""Single-process inference server: loads heavy engines once, serves via Unix socket."""

import logging
import socket
import stat
import threading
from multiprocessing.synchronize import Event
from pathlib import Path
from typing import Any

from finreportparser.serve.client import _recv_msg, _send_msg
from finreportparser.serve.protocol import REQUEST_TIMEOUT, TaskType, make_response
from finreportparser.types import BBox

logger = logging.getLogger(__name__)


class InferenceServer:
    def __init__(self, socket_path: Path, config):
        self.socket_path = socket_path
        self.config = config
        self._ocr = None
        self._structure = None
        self._vlm = None
        self._running = False
        self._lock = threading.Lock()
        self._inference_lock = threading.Lock()

    def _get_ocr(self):
        with self._lock:
            if self._ocr is None:
                from finreportparser.ocr import get_ocr_engine

                self._ocr = get_ocr_engine(self.config.ocr_backend, self.config)
            return self._ocr

    def _get_structure(self):
        with self._lock:
            if self._structure is None:
                from finreportparser.ocr import get_structure_extractor

                self._structure = get_structure_extractor(self.config.table_backend, self.config)
            return self._structure

    def _handle_request(self, data: dict) -> dict:
        try:
            task = TaskType(data["task"])
            image_bytes = data["image"]
            if not isinstance(image_bytes, bytes):
                raise ValueError("The image must contain encoded image bytes")
            # OCR/structure engines are shared by all clients and may not be thread safe.
            with self._inference_lock:
                return self._infer(task, image_bytes)
        except Exception as e:
            logger.exception("Inference error")
            return make_response(False, error=str(e))

    def _infer(self, task: TaskType, image_bytes: bytes) -> dict:
        if task == TaskType.OCR:
            engine = self._get_ocr()
            lines = engine.predict(image_bytes)
            # Serialize lines (they might be custom objects)
            # A common pattern is converting to dict
            serialized_lines = [
                {
                    "text": getattr(L, "text", ""),
                    "confidence": getattr(L, "confidence", 1.0),
                    "bbox": getattr(L, "bbox", None),
                    "type": getattr(L, "type", "text"),
                }
                for L in lines
            ]
            return make_response(True, result=serialized_lines)

        elif task == TaskType.STRUCTURE:
            extractor = self._get_structure()
            if hasattr(extractor, "extract_tables"):
                raw_extracts = extractor.extract_tables(image_bytes)
            else:
                gfm = extractor.extract_table(image_bytes)
                raw_extracts = [gfm] if gfm.strip() else []

            # Serialize tables
            serialized_tables: list[dict[str, Any]] = []
            for item in raw_extracts:
                if isinstance(item, str):
                    serialized_tables.append({"gfm": item, "html": "", "bbox": None, "confidence": 1.0})
                else:
                    bbox = getattr(item, "bbox", None)
                    serialized_tables.append(
                        {
                            "gfm": getattr(item, "gfm", ""),
                            "html": getattr(item, "html", ""),
                            "bbox": bbox.model_dump() if isinstance(bbox, BBox) else bbox,
                            "confidence": getattr(item, "confidence", 1.0),
                        }
                    )
            return make_response(True, result=serialized_tables)
        else:
            return make_response(False, error=f"Unsupported task type: {task}")

    def _client_handler(self, conn: socket.socket):
        try:
            conn.settimeout(REQUEST_TIMEOUT)
            data = _recv_msg(conn)
            resp = self._handle_request(data)
            _send_msg(conn, resp)
        except Exception:
            logger.exception("Error handling client connection")
        finally:
            conn.close()

    def _remove_stale_socket(self) -> None:
        try:
            existing = self.socket_path.lstat()
        except FileNotFoundError:
            return
        if not stat.S_ISSOCK(existing.st_mode):
            raise FileExistsError(f"Refusing to replace non-socket path: {self.socket_path}")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
            probe.settimeout(1)
            try:
                probe.connect(str(self.socket_path))
            except ConnectionRefusedError:
                current = self.socket_path.lstat()
                if (current.st_dev, current.st_ino) != (existing.st_dev, existing.st_ino):
                    raise FileExistsError(f"Socket path changed during startup: {self.socket_path}") from None
                self.socket_path.unlink()
            else:
                raise FileExistsError(f"Inference server is already listening on {self.socket_path}")

    def stop(self) -> None:
        self._running = False

    def serve_forever(self, ready_event: Event | None = None) -> None:
        self._remove_stale_socket()
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)

        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as srv:
            srv.bind(str(self.socket_path))
            bound_socket = self.socket_path.lstat()
            try:
                self.socket_path.chmod(0o600)
                srv.listen(16)
                srv.settimeout(0.5)
                self._running = True
                logger.info("InferenceServer listening on %s", self.socket_path)
                if ready_event is not None:
                    ready_event.set()

                while self._running:
                    try:
                        conn, _ = srv.accept()
                    except TimeoutError:
                        continue
                    t = threading.Thread(target=self._client_handler, args=(conn,), daemon=True)
                    t.start()
            finally:
                self._running = False
                try:
                    current = self.socket_path.lstat()
                    if (current.st_dev, current.st_ino) == (bound_socket.st_dev, bound_socket.st_ino):
                        self.socket_path.unlink()
                except FileNotFoundError:
                    pass

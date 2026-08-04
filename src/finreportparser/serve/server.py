"""Single-process inference server: loads heavy engines once, serves via Unix socket."""
import logging
import socket
import threading
from pathlib import Path

from finreportparser.serve.protocol import TaskType, make_response
from finreportparser.serve.client import _send_msg, _recv_msg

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
            params = data.get("params", {})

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
                serialized_tables = []
                for item in raw_extracts:
                    if isinstance(item, str):
                        serialized_tables.append({"gfm": item, "html": "", "bbox": None, "confidence": 1.0})
                    else:
                        serialized_tables.append({
                            "gfm": getattr(item, "gfm", ""),
                            "html": getattr(item, "html", ""),
                            "bbox": getattr(item, "bbox", None),
                            "confidence": getattr(item, "confidence", 1.0),
                        })
                return make_response(True, result=serialized_tables)
            else:
                return make_response(False, error=f"Unsupported task type: {task}")
        except Exception as e:
            logger.exception("Inference error")
            return make_response(False, error=str(e))

    def _client_handler(self, conn: socket.socket):
        try:
            data = _recv_msg(conn)
            resp = self._handle_request(data)
            _send_msg(conn, resp)
        except Exception as e:
            logger.exception("Error handling client connection")
        finally:
            conn.close()

    def serve_forever(self):
        self.socket_path.unlink(missing_ok=True)
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)

        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as srv:
            srv.bind(str(self.socket_path))
            srv.listen(16)
            self._running = True
            logger.info(f"InferenceServer listening on {self.socket_path}")

            while self._running:
                try:
                    conn, _ = srv.accept()
                    # Start a thread to handle so we can accept more
                    t = threading.Thread(target=self._client_handler, args=(conn,), daemon=True)
                    t.start()
                except Exception:
                    if self._running:
                        logger.exception("Accept error")

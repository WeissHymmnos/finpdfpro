import io
import multiprocessing as mp
import threading
import time
from typing import Any

from PIL import Image


class _P2TWorker(mp.Process):
    def __init__(self, req_q, res_q):
        super().__init__(daemon=True)
        self.req_q = req_q
        self.res_q = res_q

    def run(self):
        try:
            import torch
            from pix2text import Pix2Text

            # Prefer CPU when ORT lacks CUDAExecutionProvider even if torch.cuda
            # is true — otherwise Pix2Text init hard-fails on CPU-only ORT builds.
            device = "cpu"
            ort_providers: list[str] = []
            try:
                import onnxruntime as ort

                ort_providers = list(ort.get_available_providers())
            except Exception:
                ort_providers = []
            has_ort_cuda = "CUDAExecutionProvider" in ort_providers
            if (
                has_ort_cuda
                and hasattr(torch, "cuda")
                and torch.cuda.is_available()
            ):
                device = "cuda"
            elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                # MPS path is optional; fall back to CPU on failure below
                device = "mps"

            engine = None
            last_err: Exception | None = None
            for candidate in (device, "cpu"):
                try:
                    engine = Pix2Text(device=candidate)
                    break
                except Exception as e:
                    last_err = e
                    continue
            if engine is None:
                try:
                    engine = Pix2Text.from_config()
                except Exception as e:
                    last_err = e
                    raise RuntimeError(
                        f"Pix2Text init failed (device tried={device}, "
                        f"ort_providers={ort_providers}): {last_err}"
                    ) from e
        except Exception as e:
            self.res_q.put({"error": str(e)})
            return

        self.res_q.put("READY")

        def _clean_latex(text: str) -> str:
            if not text:
                return text
            import re
            text = text.replace(r'\!', '').replace(r'\:', '').replace(r'\,', '').replace(r'\;', '')
            text = text.replace(r'\geqslant', r'\geq').replace(r'\leqslant', r'\leq')
            text = text.replace(r'7\to', r'\mapsto')
            text = re.sub(r'\\mathrm\{\s*H\s*o\s*m\s*\}', r'\\text{Hom}', text)
            text = re.sub(r'\\mathrm\{\s*d\s*i\s*v\s*\}', r'\\text{div}', text)
            text = re.sub(r'\\mathrm\{\s*([a-zA-Z\s]+)\s*\}', lambda m: r'\mathrm{' + m.group(1).replace(' ', '') + '}', text)
            text = re.sub(r'\\operatorname\{\s*s\s*e\s*c\s*\}', r'\\sec', text)
            text = re.sub(r'\\operatorname\{\s*l\s*o\s*g\s*\}', r'\\log', text)
            text = re.sub(r'\\operatorname\{\s*s\s*i\s*n\s*\}', r'\\sin', text)
            text = re.sub(r'\\operatorname\{\s*c\s*o\s*s\s*\}', r'\\cos', text)
            text = re.sub(r'\\operatorname\{\s*t\s*a\s*n\s*\}', r'\\tan', text)
            text = re.sub(r'\\operatorname\{\s*v\s*e\s*r\s*s\s*\}', r'\\vers', text)
            text = re.sub(r'\\operatorname\{\s*d\s*\}', 'd', text)
            text = re.sub(r'\\pmb\{\s*([a-zA-Z0-9]+)\s*\}', r'\1', text)
            text = re.sub(r'\\boldmath\s*~?\s*([a-zA-Z0-9]+)\s*~?', r'\1', text)
            text = re.sub(r'\\frac1\s+([a-zA-Z0-9])', r'\\frac{1}{\1}', text)
            text = re.sub(r'\\frac\s+([a-zA-Z0-9])\s+([a-zA-Z0-9])', r'\\frac{\1}{\2}', text)
            text = re.sub(r'\bd\s+([a-zA-Z])\b', r'd\1', text)
            text = re.sub(r'\^\{(\d)\}', r'^\1', text)
            return text

        while True:
            try:
                task = self.req_q.get()
                if task is None:
                    break
                task_id, method, args = task
                if method == "recognize_formula":
                    img_bytes = args[0]
                    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
                    res = engine.recognize_formula(img)
                    self.res_q.put((task_id, _clean_latex(str(res)) if res else None))
                elif method == "recognize_page_markdown":
                    img_bytes = args[0]
                    import tempfile
                    with tempfile.NamedTemporaryFile(suffix=".png") as tmp:
                        tmp.write(img_bytes)
                        tmp.flush()
                        res = engine.recognize_page(tmp.name)
                        md = res.to_markdown("/tmp/p2t_out") if hasattr(res, "to_markdown") else str(res)
                        self.res_q.put((task_id, _clean_latex(md)))
                elif method == "recognize_page_elements":
                    img_bytes = args[0]
                    import tempfile
                    with tempfile.NamedTemporaryFile(suffix=".png") as tmp:
                        tmp.write(img_bytes)
                        tmp.flush()
                        res = engine.recognize_page(tmp.name)
                        elements = []
                        if hasattr(res, "out_elements"):
                            for e in res.out_elements:
                                pos = e.position
                                if hasattr(pos, "tolist"):
                                    pos = pos.tolist()

                                etype = str(getattr(e, "type", ""))
                                text = _clean_latex(e.text or "")
                                if etype == "embedding":
                                    text = f"${text}$"
                                elif etype == "title":
                                    text = f"# {text}"

                                elements.append({"text": text, "bbox": pos, "type": etype})
                        elif isinstance(res, list):
                            for e in res:
                                pos = e.get("position") if isinstance(e, dict) else getattr(e, "position", None)
                                if hasattr(pos, "tolist"):
                                    pos = pos.tolist()
                                text = e.get("text", "") if isinstance(e, dict) else getattr(e, "text", "")
                                etype = e.get("type", "") if isinstance(e, dict) else getattr(e, "type", "")
                                elements.append({"text": _clean_latex(text), "bbox": pos, "type": str(etype)})
                        self.res_q.put((task_id, elements))
                else:
                    self.res_q.put((task_id, None))
            except Exception:
                self.res_q.put((task_id, None)) # Silently fail or log in real life


class Pix2TextClient:
    _instance = None
    _lock = threading.Lock()
    # Cache permanent init failure so we do not re-spawn a dying worker on
    # every formula crop (was multi-second per attempt on CPU-only ORT).
    _init_error: Exception | None = None

    def __init__(self):
        self.req_q = mp.Queue()
        self.res_q = mp.Queue()
        self.worker = _P2TWorker(self.req_q, self.res_q)
        self.worker.start()

        # wait for ready
        ready = self.res_q.get()
        if ready != "READY":
            try:
                self.worker.terminate()
                self.worker.join(timeout=2.0)
            except Exception:
                pass
            raise RuntimeError(f"Pix2Text worker failed to initialize: {ready}")

        self._task_count = 0
        self._results = {}

        self._reader_thread = threading.Thread(target=self._read_results, daemon=True)
        self._reader_thread.start()

    def _read_results(self):
        while True:
            try:
                res = self.res_q.get()
                if res is None:
                    break
                task_id, val = res
                self._results[task_id] = val
            except Exception:
                break

    @classmethod
    def get_instance(cls):
        with cls._lock:
            if cls._init_error is not None:
                raise RuntimeError(
                    f"Pix2Text worker unavailable (cached): {cls._init_error}"
                ) from cls._init_error
            if cls._instance is None:
                try:
                    cls._instance = cls()
                except Exception as e:
                    cls._init_error = e
                    raise
            return cls._instance

    def call(self, method: str, *args) -> Any:
        self._task_count += 1
        tid = self._task_count
        self.req_q.put((tid, method, args))
        # wait for result
        while tid not in self._results:
            time.sleep(0.01)
        return self._results.pop(tid)

    @classmethod
    def close(cls):
        with cls._lock:
            if cls._instance is not None:
                cls._instance.req_q.put(None)
                cls._instance.worker.join(timeout=5.0)
                if cls._instance.worker.is_alive():
                    cls._instance.worker.terminate()
                    cls._instance.worker.join()
                cls._instance.res_q.put(None)
                cls._instance = None
            # Do not clear _init_error: permanent init failures stay cached
            # for process lifetime. Call reset_for_tests() in unit tests.

    @classmethod
    def reset_for_tests(cls) -> None:
        """Clear singleton + cached init error (tests only)."""
        with cls._lock:
            if cls._instance is not None:
                try:
                    cls._instance.req_q.put(None)
                    cls._instance.worker.join(timeout=1.0)
                    if cls._instance.worker.is_alive():
                        cls._instance.worker.terminate()
                except Exception:
                    pass
                cls._instance = None
            cls._init_error = None

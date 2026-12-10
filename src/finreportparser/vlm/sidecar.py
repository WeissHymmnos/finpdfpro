import logging
import subprocess
import time
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)


class LlamaServerManager:
    def __init__(self, model_path: str, port: int = 8080, host: str = "127.0.0.1"):
        self.model_path = model_path
        self.port = port
        self.host = host
        self.process: subprocess.Popen | None = None

    def start(self) -> None:
        if self.process is not None:
            if self.process.poll() is None:
                return
            self.stop()

        cmd = [
            "llama-server",
            "-m",
            self.model_path,
            "--port",
            str(self.port),
            "--host",
            self.host,
            "--no-mmproj-offload",
            "-ngl",
            "0",
        ]

        logger.info("Starting llama-server: %s", " ".join(cmd))
        # Inherit output: unread pipes fill up and can stall model loading/inference.
        self.process = subprocess.Popen(cmd)
        try:
            self._wait_for_health()
        except BaseException:
            self.stop()
            raise

    def stop(self) -> None:
        if self.process is not None:
            logger.info("Stopping llama-server")
            process = self.process
            try:
                if process.poll() is None:
                    process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            finally:
                self.process = None

    def _wait_for_health(self, timeout: int = 30) -> None:
        start_time = time.monotonic()
        url = f"http://{self.host}:{self.port}/health"

        while time.monotonic() - start_time < timeout:
            if self.process and self.process.poll() is not None:
                raise RuntimeError(f"llama-server exited prematurely with code {self.process.returncode}")

            try:
                req = urllib.request.Request(url)
                with urllib.request.urlopen(req, timeout=1) as response:
                    if response.status == 200:
                        logger.info("llama-server is healthy")
                        return
            except (urllib.error.URLError, OSError) as e:
                logger.debug("Health check failed: %s", e)

            time.sleep(1)

        raise TimeoutError("llama-server failed to become healthy within timeout")

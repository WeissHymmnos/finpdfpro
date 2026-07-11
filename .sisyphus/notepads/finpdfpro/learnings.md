
## Task 10: PP-OCRv6 engine wrapper
- When wrapping heavy dependencies like PaddleOCR, use lazy imports inside the class methods (e.g., `__init__` or `_ensure_engine`) to avoid slowing down the entire application startup and to allow the application to run without the dependency if the feature is not used.
- Provide clear and actionable error messages when a lazy import fails, including the exact installation command needed (e.g., `uv pip install paddlepaddle==3.2.0 paddleocr`).
- Use `pytest.mark` to skip tests that require heavy dependencies when they are not installed, ensuring the test suite can still run quickly in environments without them.

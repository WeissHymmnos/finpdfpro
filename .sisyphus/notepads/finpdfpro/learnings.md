
## Task 10: PP-OCRv6 engine wrapper
- When wrapping heavy dependencies like PaddleOCR, use lazy imports inside the class methods (e.g., `__init__` or `_ensure_engine`) to avoid slowing down the entire application startup and to allow the application to run without the dependency if the feature is not used.
- Provide clear and actionable error messages when a lazy import fails, including the exact installation command needed (e.g., `uv pip install paddlepaddle==3.2.0 paddleocr`).
- Use `pytest.mark` to skip tests that require heavy dependencies when they are not installed, ensuring the test suite can still run quickly in environments without them.

## Task 8: PDF image + bbox extract + render crop
- `fitz.utils.pixmap_to_pil` does NOT exist in the installed PyMuPDF version. Use `pix.tobytes("png")` to get PNG bytes, then pass to `resize_image_bytes` which accepts bytes input.
- PyMuPDF `page.get_image_info(xrefs=True)` is the primary API for image bbox extraction; the `xrefs` kwarg may not be supported in older versions, so wrap in try/except and fall back to `get_image_info()` without kwargs, then to `get_images(full=True)` + `get_image_rects(xref)`.
- `page.get_pixmap(matrix=Matrix(zoom, zoom), clip=Rect(...))` renders a clipped region at controlled DPI. DPI/72.0 gives the zoom factor.
- `resize_pil` in image_prep clamps max_edge to [512, 768] and only downscales (no upscale), so small images pass through unchanged.
- `page.parent` gives the Document object from a Page, needed for `fitz.Pixmap(doc, xref)` to extract raw image by xref.

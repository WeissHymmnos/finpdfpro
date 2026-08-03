"""Layout detection abstraction — model-agnostic interface."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

import ast

@dataclass
class LayoutRegion:
    label: str
    bbox: tuple[float, float, float, float]
    confidence: float

class LayoutDetector:
    """ONNX Runtime layout detection wrapper for YOLOv10-based DocLayout-YOLO."""
    def __init__(self, model_path: Path | str):
        import onnxruntime as ort
        self.session = ort.InferenceSession(
            str(model_path),
            providers=["CPUExecutionProvider"],
        )
        self.input_name = self.session.get_inputs()[0].name
        
        # Load metadata using ONNX Runtime
        meta = self.session.get_modelmeta()
        custom_meta = meta.custom_metadata_map
        self.names = ast.literal_eval(custom_meta.get("names", "{}"))
        self.stride = int(ast.literal_eval(custom_meta.get("stride", "32")))

    def _resize_and_pad(self, image: np.ndarray, new_shape: int | tuple[int, int]) -> tuple[np.ndarray, float, tuple[int, int]]:
        import cv2
        if isinstance(new_shape, int):
            new_shape = (new_shape, new_shape)
        h, w = image.shape[:2]
        new_h, new_w = new_shape
        r = min(new_h / h, new_w / w)
        resized_h, resized_w = int(round(h * r)), int(round(w * r))
        image = cv2.resize(image, (resized_w, resized_h), interpolation=cv2.INTER_LINEAR)
        pad_w = (new_w - resized_w) % self.stride
        pad_h = (new_h - resized_h) % self.stride
        top, bottom = pad_h // 2, pad_h - pad_h // 2
        left, right = pad_w // 2, pad_w - pad_w // 2
        image = cv2.copyMakeBorder(
            image, top, bottom, left, right, cv2.BORDER_CONSTANT, value=(114, 114, 114)
        )
        return image, r, (left, top)

    def detect(self, page_image: np.ndarray) -> list[LayoutRegion]:
        import cv2
        orig_h, orig_w = page_image.shape[:2]
        img_bgr = cv2.cvtColor(page_image, cv2.COLOR_RGB2BGR)
        target_size = int(max(orig_h, orig_w) / self.stride) * self.stride
        if target_size < 1024:
            target_size = 1024
        pix, gain, (pad_x, pad_y) = self._resize_and_pad(img_bgr, target_size)
        
        pix = np.transpose(pix, (2, 0, 1))  # CHW
        pix = np.expand_dims(pix, axis=0)  # BCHW
        pix = pix.astype(np.float32) / 255.0

        preds = self.session.run(None, {self.input_name: pix})[0]
        preds = preds[preds[..., 4] > 0.15]
        
        regions = []
        for p in preds:
            x0, y0, x1, y1 = p[:4]
            # scale back
            x0 = (x0 - pad_x) / gain
            y0 = (y0 - pad_y) / gain
            x1 = (x1 - pad_x) / gain
            y1 = (y1 - pad_y) / gain
            conf = float(p[4])
            cls_id = int(p[5])
            label = self.names.get(cls_id, str(cls_id))
            regions.append(LayoutRegion(
                label=label,
                bbox=(float(x0), float(y0), float(x1), float(y1)),
                confidence=conf
            ))
            
        regions.sort(key=lambda r: r.confidence, reverse=True)
        return regions

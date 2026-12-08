"""Local RapidOCR (ONNX) engine for automatic page text-box detection and offline OCR."""

from __future__ import annotations

import io
from typing import Any

import numpy as np
from PIL import Image, ImageOps


class LocalOCREngine:
    """Lazy-loaded RapidOCR wrapper returning normalized bounding boxes and text."""

    def __init__(self) -> None:
        self._ocr: Any = None
        self._init_error: str | None = None

    @property
    def available(self) -> bool:
        if self._ocr is not None:
            return True
        if self._init_error is not None:
            return False
        try:
            import rapidocr_onnxruntime  # noqa: F401
            return True
        except Exception:
            return False

    def _get_ocr(self) -> Any:
        if self._ocr is None:
            try:
                from rapidocr_onnxruntime import RapidOCR

                self._ocr = RapidOCR()
            except Exception as exc:
                self._init_error = str(exc)
                raise RuntimeError(f"RapidOCR 初始化失败：{exc}") from exc
        return self._ocr

    def detect_and_read(self, image_bytes: bytes, invert: bool = False) -> dict[str, Any]:
        with Image.open(io.BytesIO(image_bytes)) as raw_img:
            img = ImageOps.exif_transpose(raw_img).convert("RGB")
            if invert:
                img = ImageOps.invert(img)
            width, height = img.size
            arr = np.asarray(img)

        ocr = self._get_ocr()
        result, _ = ocr(arr)
        boxes: list[dict[str, Any]] = []
        texts: list[str] = []

        if result:
            for item in result:
                if len(item) < 3:
                    continue
                poly, text, score = item[0], str(item[1]).strip(), float(item[2])
                xs = [float(p[0]) for p in poly]
                ys = [float(p[1]) for p in poly]
                x0 = max(0.0, min(xs))
                y0 = max(0.0, min(ys))
                x1 = min(float(width), max(xs))
                y1 = min(float(height), max(ys))
                if x1 <= x0 or y1 <= y0:
                    continue
                boxes.append(
                    {
                        "x": round(x0 / width, 5),
                        "y": round(y0 / height, 5),
                        "w": round((x1 - x0) / width, 5),
                        "h": round((y1 - y0) / height, 5),
                        "text": text,
                        "confidence": round(max(0.0, min(1.0, score)), 4),
                    }
                )
                if text:
                    texts.append(text)

        return {
            "width": width,
            "height": height,
            "boxes": boxes,
            "full_text": "\n".join(texts),
        }

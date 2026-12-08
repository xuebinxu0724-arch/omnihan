"""100k CJK glyph visual vector search engine (144-dim multi-directional gradient + density).

Pure Pillow + vectorized NumPy implementation: zero PyTorch/GPU overhead,
~12 MB on disk, ~8 ms query time across 102,999 Unicode CJK characters on CPU.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageFilter, ImageOps

GRID_SIZE = 4
NUM_BINS = 8
CANVAS_SIZE = 64
INNER_SIZE = 52
VECTOR_DIM = GRID_SIZE * GRID_SIZE * (NUM_BINS + 1)  # 4*4*(8+1) = 144


def _otsu_threshold_fast(arr: np.ndarray) -> float:
    hist = np.bincount(arr.astype(np.uint8).ravel(), minlength=256).astype(np.float64)
    total = float(hist.sum())
    if total <= 0:
        return 128.0
    bins = np.arange(256, dtype=np.float64)
    w_b = np.cumsum(hist)
    w_f = total - w_b
    sum_total = float(np.dot(bins, hist))
    sum_b = np.cumsum(bins * hist)
    valid = (w_b > 0) & (w_f > 0)
    if not np.any(valid):
        return 128.0
    m_b = np.zeros(256, dtype=np.float64)
    m_f = np.zeros(256, dtype=np.float64)
    m_b[valid] = sum_b[valid] / w_b[valid]
    m_f[valid] = (sum_total - sum_b[valid]) / w_f[valid]
    var_between = w_b * w_f * (m_b - m_f) ** 2
    return float(np.argmax(var_between))


def _crop_and_center(ink: np.ndarray, blur: bool = True) -> np.ndarray | None:
    mask = ink > 0.20
    if not np.any(mask):
        return None
    ys, xs = np.where(mask)
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    crop = ink[y0:y1, x0:x1]

    ch, cw = crop.shape
    scale = INNER_SIZE / float(max(ch, cw))
    nh = max(1, int(round(ch * scale)))
    nw = max(1, int(round(cw * scale)))

    crop_img = Image.fromarray((crop * 255.0).astype(np.uint8), mode="L").resize(
        (nw, nh), Image.Resampling.BILINEAR
    )
    canvas = Image.new("L", (CANVAS_SIZE, CANVAS_SIZE), 0)
    ox = (CANVAS_SIZE - nw) // 2
    oy = (CANVAS_SIZE - nh) // 2
    canvas.paste(crop_img, (ox, oy))
    if blur:
        canvas = canvas.filter(ImageFilter.GaussianBlur(radius=0.8))
    return np.asarray(canvas, dtype=np.float32) * (1.0 / 255.0)


def normalize_clean_glyph(img: Image.Image) -> np.ndarray | None:
    """Fast path for clean rendered white-background black-ink font glyphs."""
    arr = np.asarray(img, dtype=np.float32)
    ink = (255.0 - arr) * (1.0 / 255.0)
    return _crop_and_center(ink, blur=True)


def normalize_glyph_array(img: Image.Image, invert: bool = False) -> np.ndarray | None:
    """Convert any real-world character image to a centered 64x64 float32 ink map in [0, 1]."""
    gray = ImageOps.exif_transpose(img).convert("L")
    if invert:
        gray = ImageOps.invert(gray)

    arr = np.asarray(gray, dtype=np.float32)
    h, w = arr.shape
    if h < 2 or w < 2:
        return None

    # Auto-detect light-on-dark if border pixels are dark
    border = np.concatenate([arr[0, :], arr[-1, :], arr[:, 0], arr[:, -1]])
    if float(np.median(border)) < 110.0:
        arr = 255.0 - arr

    thresh = _otsu_threshold_fast(arr)
    bg = max(thresh + 25.0, float(np.percentile(arr, 85)))
    fg = min(thresh - 25.0, float(np.percentile(arr, 10)))
    span = max(bg - fg, 30.0)
    ink = np.clip((bg - arr) / span, 0.0, 1.0)
    return _crop_and_center(ink, blur=True)


def extract_glyph_vector_from_norm(ink: np.ndarray) -> np.ndarray:
    """Vectorized 144-dim L2-normalized RootHOG-8dir + density vector from 64x64 ink array."""
    p = np.pad(ink, 1, mode="edge")
    gx = (
        (p[:-2, 2:] + 2.0 * p[1:-1, 2:] + p[2:, 2:])
        - (p[:-2, :-2] + 2.0 * p[1:-1, :-2] + p[2:, :-2])
    )
    gy = (
        (p[2:, :-2] + 2.0 * p[2:, 1:-1] + p[2:, 2:])
        - (p[:-2, :-2] + 2.0 * p[:-2, 1:-1] + p[:-2, 2:])
    )
    mag = np.hypot(gx, gy)
    ang = (np.arctan2(gy, gx) + np.pi) * (NUM_BINS / (2.0 * np.pi))
    f_ang = np.floor(ang)
    bin0 = f_ang.astype(np.int32) % NUM_BINS
    bin1 = (bin0 + 1) % NUM_BINS
    w1 = ang - f_ang
    w0 = 1.0 - w1

    cell = CANVAS_SIZE // GRID_SIZE  # 16
    # Reshape into (4, 16, 4, 16) -> (16, 256) cells in one vectorized pass
    m0 = (mag * w0).reshape(GRID_SIZE, cell, GRID_SIZE, cell).transpose(0, 2, 1, 3).reshape(16, 256)
    m1 = (mag * w1).reshape(GRID_SIZE, cell, GRID_SIZE, cell).transpose(0, 2, 1, 3).reshape(16, 256)
    b0 = bin0.reshape(GRID_SIZE, cell, GRID_SIZE, cell).transpose(0, 2, 1, 3).reshape(16, 256)
    b1 = bin1.reshape(GRID_SIZE, cell, GRID_SIZE, cell).transpose(0, 2, 1, 3).reshape(16, 256)

    feats = np.empty((16, NUM_BINS + 1), dtype=np.float32)
    for b in range(NUM_BINS):
        feats[:, b] = (m0 * (b0 == b)).sum(axis=1) + (m1 * (b1 == b)).sum(axis=1)
    feats[:, NUM_BINS] = (
        ink.reshape(GRID_SIZE, cell, GRID_SIZE, cell).mean(axis=(1, 3)).ravel() * 12.0
    )

    vec = np.sqrt(np.maximum(feats.ravel(), 0.0))
    norm = float(np.linalg.norm(vec))
    if norm > 1e-6:
        vec *= 1.0 / norm
    return vec


def extract_glyph_vector(image_bytes: bytes, invert: bool = False) -> np.ndarray | None:
    with Image.open(io.BytesIO(image_bytes)) as img:
        norm = normalize_glyph_array(img, invert=invert)
    if norm is None:
        return None
    return extract_glyph_vector_from_norm(norm)


class GlyphSearchEngine:
    """In-memory int8/float32 visual glyph retriever across ~100k CJK characters."""

    def __init__(self, index_path: Path) -> None:
        self.index_path = index_path
        self._vectors: np.ndarray | None = None
        self._codepoints: np.ndarray | None = None
        self._styles: np.ndarray | None = None
        self._loaded = False

    @property
    def available(self) -> bool:
        return self.index_path.is_file() and self.index_path.stat().st_size > 0

    def _ensure_loaded(self) -> bool:
        if self._loaded:
            return self._vectors is not None
        self._loaded = True
        if not self.available:
            return False
        data = np.load(self.index_path)
        raw_vecs = data["vectors"]
        if raw_vecs.dtype == np.int8:
            self._vectors = raw_vecs.astype(np.float32) * (1.0 / 127.0)
        else:
            self._vectors = raw_vecs.astype(np.float32)
        self._codepoints = data["codepoints"].astype(np.int32)
        self._styles = (
            data["styles"].astype(np.uint8)
            if "styles" in data
            else np.zeros(len(self._codepoints), dtype=np.uint8)
        )
        return True

    def stats(self) -> dict[str, Any]:
        if not self.available:
            return {"available": False, "vectors": 0, "unique_chars": 0}
        self._ensure_loaded()
        if self._codepoints is None:
            return {"available": False, "vectors": 0, "unique_chars": 0}
        return {
            "available": True,
            "vectors": int(len(self._codepoints)),
            "unique_chars": int(len(np.unique(self._codepoints))),
            "dim": VECTOR_DIM,
        }

    def search_bytes(
        self,
        image_bytes: bytes,
        *,
        top_k: int = 12,
        invert: bool = False,
    ) -> list[dict[str, Any]]:
        if not self._ensure_loaded() or self._vectors is None or self._codepoints is None:
            return []
        qvec = extract_glyph_vector(image_bytes, invert=invert)
        if qvec is None:
            return []

        scores = self._vectors @ qvec
        pool_k = min(len(scores), max(top_k * 4, 48))
        top_idx = np.argpartition(scores, -pool_k)[-pool_k:]
        top_idx = top_idx[np.argsort(scores[top_idx])[::-1]]

        results: list[dict[str, Any]] = []
        seen: set[int] = set()
        for idx in top_idx:
            cp = int(self._codepoints[idx])
            if cp in seen:
                continue
            seen.add(cp)
            sim = float(scores[idx])
            results.append(
                {
                    "char": chr(cp),
                    "codepoint": cp,
                    "hex": f"U+{cp:04X}",
                    "similarity": round(max(0.0, min(1.0, sim)), 4),
                    "style": "kai" if int(self._styles[idx]) == 1 else "print",
                }
            )
            if len(results) >= top_k:
                break
        return results

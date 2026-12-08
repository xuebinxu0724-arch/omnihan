#!/usr/bin/env python3
"""Render ~100,000 Unicode CJK characters from open-source fonts and build data/glyph_index.npz."""

from __future__ import annotations

import os
import sqlite3
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.engines.glyph_search import (  # noqa: E402
    VECTOR_DIM,
    extract_glyph_vector_from_norm,
    normalize_clean_glyph,
)

FONTS_DIR = ROOT / "data" / "fonts"
DB_PATH = ROOT / "data" / "omnihan.db"
OUT_PATH = ROOT / "data" / "glyph_index.npz"

PRIMARY_FONT_CHAIN = [
    "noto-sans-sc/NotoSansSC-Regular.otf",
    "plangothic/PlangothicP1-Regular.ttf",
    "plangothic/PlangothicP2-Regular.ttf",
    "jigmo/Jigmo.ttf",
    "jigmo/Jigmo2.ttf",
    "jigmo/Jigmo3.ttf",
]
KAI_FONT = "lxgw-wenkai/LXGWWenKai-Regular.ttf"


def _load_cmap(font_path: Path) -> set[int]:
    tt = TTFont(font_path, lazy=True)
    cmap = tt.getBestCmap() or {}
    tt.close()
    return set(cmap.keys())


def _render_chunk(args: tuple[str, list[int], int]) -> tuple[list[int], list[np.ndarray], int]:
    font_path_str, cps, style_id = args
    font = ImageFont.truetype(font_path_str, 58)
    out_cps: list[int] = []
    out_vecs: list[np.ndarray] = []

    for cp in cps:
        ch = chr(cp)
        img = Image.new("L", (76, 76), 255)
        draw = ImageDraw.Draw(img)
        draw.text((9, 6), ch, fill=0, font=font)
        norm = normalize_clean_glyph(img)
        if norm is None:
            continue
        vec = extract_glyph_vector_from_norm(norm)
        out_cps.append(cp)
        out_vecs.append(vec)
    return out_cps, out_vecs, style_id


def build_index() -> None:
    t0 = time.time()
    if not DB_PATH.is_file():
        raise FileNotFoundError(f"Dictionary DB not found: {DB_PATH}")

    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT codepoint, frequency FROM characters ORDER BY codepoint ASC").fetchall()
    conn.close()
    all_cps = [int(r[0]) for r in rows]
    common_cps = {int(r[0]) for r in rows if int(r[1]) <= 6 and 0x4E00 <= int(r[0]) <= 0x9FFF}
    print(f"==> Loaded {len(all_cps):,} codepoints from {DB_PATH.name} ({len(common_cps):,} BMP chars)")

    # Map each codepoint to the first available font in the fallback chain
    font_buckets: dict[str, list[int]] = {}
    remaining = set(all_cps)

    for rel in PRIMARY_FONT_CHAIN:
        fpath = FONTS_DIR / rel
        if not fpath.is_file():
            print(f"  [skip] missing font {rel}")
            continue
        cmap = _load_cmap(fpath)
        matched = sorted(remaining & cmap)
        if matched:
            font_buckets[str(fpath)] = matched
            remaining -= set(matched)
            print(f"  [map] {rel}: {len(matched):,} glyphs")

    print(f"==> Primary coverage: {len(all_cps) - len(remaining):,} / {len(all_cps):,} characters")

    # Prepare parallel tasks (chunk size 1500 per worker batch)
    tasks: list[tuple[str, list[int], int]] = []
    chunk_size = 1500
    for fpath_str, cps in font_buckets.items():
        for i in range(0, len(cps), chunk_size):
            tasks.append((fpath_str, cps[i : i + chunk_size], 0))

    # Also add Kai prototype for BMP characters so handwriting & Kai queries match even better
    kai_path = FONTS_DIR / KAI_FONT
    if kai_path.is_file():
        kai_cmap = _load_cmap(kai_path)
        kai_matched = sorted(common_cps & kai_cmap)
        print(f"  [map] {KAI_FONT} (Kai prototype): {len(kai_matched):,} glyphs")
        for i in range(0, len(kai_matched), chunk_size):
            tasks.append((str(kai_path), kai_matched[i : i + chunk_size], 1))

    workers = max(1, min(os.cpu_count() or 2, 8))
    print(f"==> Extracting {VECTOR_DIM}-dim glyph vectors across {len(tasks)} batches ({workers} workers)...")

    final_cps: list[int] = []
    final_vecs: list[np.ndarray] = []
    final_styles: list[int] = []

    with ProcessPoolExecutor(max_workers=workers) as pool:
        for done_idx, (cps_out, vecs_out, style_id) in enumerate(pool.map(_render_chunk, tasks), start=1):
            final_cps.extend(cps_out)
            final_vecs.extend(vecs_out)
            final_styles.extend([style_id] * len(cps_out))
            if done_idx % 15 == 0 or done_idx == len(tasks):
                print(f"  [progress] {done_idx}/{len(tasks)} batches ({len(final_cps):,} vectors, {time.time() - t0:.1f}s)")

    mat = np.vstack(final_vecs).astype(np.float32)
    # Quantize L2-normalized vectors [0, 1] into int8 [0, 127] for tiny footprint (~12 MB)
    mat_q = np.clip(np.round(mat * 127.0), -127, 127).astype(np.int8)
    cps_arr = np.asarray(final_cps, dtype=np.int32)
    styles_arr = np.asarray(final_styles, dtype=np.uint8)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = OUT_PATH.with_suffix(".tmp.npz")
    np.savez_compressed(tmp_out, vectors=mat_q, codepoints=cps_arr, styles=styles_arr)
    tmp_out.replace(OUT_PATH)

    uniq = len(np.unique(cps_arr))
    size_mb = OUT_PATH.stat().st_size / 1048576.0
    print(f"==> Saved {OUT_PATH} ({size_mb:.1f} MB, {len(cps_arr):,} vectors, {uniq:,} unique chars in {time.time() - t0:.1f}s)")


if __name__ == "__main__":
    build_index()

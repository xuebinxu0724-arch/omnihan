#!/usr/bin/env python3
"""Download open-source ~100k CJK fonts and Unihan/IDS dictionary sources."""

from __future__ import annotations

import shutil
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

ASSETS: list[dict[str, str | bool]] = [
    {
        "name": "Noto Sans SC v2.004 (Static OTF)",
        "url": "https://github.com/notofonts/noto-cjk/releases/download/Sans2.004/18_NotoSansSC.zip",
        "dest": "fonts/noto-sans-sc/18_NotoSansSC.zip",
        "unzip": True,
    },
    {
        "name": "Noto Sans SC Variable TTF",
        "url": "https://github.com/google/fonts/raw/main/ofl/notosanssc/NotoSansSC%5Bwght%5D.ttf",
        "dest": "fonts/noto-sans-sc/NotoSansSC[wght].ttf",
        "unzip": False,
    },
    {
        "name": "Noto Serif SC v2.003 (Static OTF)",
        "url": "https://github.com/notofonts/noto-cjk/releases/download/Serif2.003/14_NotoSerifSC.zip",
        "dest": "fonts/noto-serif-sc/14_NotoSerifSC.zip",
        "unzip": True,
    },
    {
        "name": "Plangothic P1 V2.9.5795 (CJK Ext A-I Sans)",
        "url": "https://github.com/Fitzgerald-Porthmouth-Koenigsegg/Plangothic_Project/releases/download/V2.9.5795/PlangothicP1-Regular.ttf",
        "dest": "fonts/plangothic/PlangothicP1-Regular.ttf",
        "unzip": False,
    },
    {
        "name": "Plangothic P2 V2.9.5795 (CJK Ext A-I Sans)",
        "url": "https://github.com/Fitzgerald-Porthmouth-Koenigsegg/Plangothic_Project/releases/download/V2.9.5795/PlangothicP2-Regular.ttf",
        "dest": "fonts/plangothic/PlangothicP2-Regular.ttf",
        "unzip": False,
    },
    {
        "name": "Jigmo 20250912 (CJK Full Serif ~100k glyphs, CC0)",
        "url": "https://kamichikoichi.github.io/jigmo/Jigmo-20250912.zip",
        "dest": "fonts/jigmo/Jigmo-20250912.zip",
        "unzip": True,
    },
    {
        "name": "LXGW WenKai v1.530 (Open-source Kai)",
        "url": "https://github.com/lxgw/LxgwWenKai/releases/download/v1.530/LXGWWenKai-Regular.ttf",
        "dest": "fonts/lxgw-wenkai/LXGWWenKai-Regular.ttf",
        "unzip": False,
    },
    {
        "name": "Unicode Unihan Database (latest)",
        "url": "https://www.unicode.org/Public/UCD/latest/ucd/Unihan.zip",
        "dest": "raw/Unihan.zip",
        "unzip": False,
    },
    {
        "name": "BabelStone IDS (Full CJK Ideographic Description Sequences)",
        "url": "https://www.babelstone.co.uk/CJK/IDS.TXT",
        "dest": "raw/IDS.TXT",
        "unzip": False,
    },
]


def download(url: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.stat().st_size > 0:
        print(f"  [skip] {target.relative_to(ROOT)} already exists")
        return
    print(f"  [down] {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "OmniHan-AssetFetcher/1.0"})
    tmp = target.with_suffix(target.suffix + ".part")
    with urllib.request.urlopen(req, timeout=120) as resp, tmp.open("wb") as fh:
        shutil.copyfileobj(resp, fh)
    tmp.replace(target)
    print(f"  [done] {target.relative_to(ROOT)} ({target.stat().st_size / 1048576:.1f} MB)")


def main() -> None:
    for item in ASSETS:
        name = str(item["name"])
        url = str(item["url"])
        dest = DATA_DIR / str(item["dest"])
        print(f"==> {name}")
        download(url, dest)
        if item.get("unzip"):
            print(f"  [unzip] {dest.name} -> {dest.parent.relative_to(ROOT)}")
            with zipfile.ZipFile(dest, "r") as zf:
                zf.extractall(dest.parent)
    print("All assets ready.")


if __name__ == "__main__":
    main()

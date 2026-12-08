#!/usr/bin/env python3
"""Download open-source ~100k CJK fonts and Unihan/IDS dictionary sources.

Pass --runtime-only (used in Docker/Cloud Run builds) to keep only the 9 runtime
font binaries and remove large archive files after extraction.
"""

from __future__ import annotations

import argparse
import shutil
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

ASSETS: list[dict[str, object]] = [
    {
        "name": "Noto Sans SC v2.004 (Static OTF)",
        "url": "https://github.com/notofonts/noto-cjk/releases/download/Sans2.004/18_NotoSansSC.zip",
        "dest": "fonts/noto-sans-sc/18_NotoSansSC.zip",
        "unzip": True,
        "keep_files": ["NotoSansSC-Regular.otf", "NotoSansSC-Bold.otf"],
    },
    {
        "name": "Noto Sans SC Variable TTF",
        "url": "https://github.com/google/fonts/raw/main/ofl/notosanssc/NotoSansSC%5Bwght%5D.ttf",
        "dest": "fonts/noto-sans-sc/NotoSansSC[wght].ttf",
        "unzip": False,
        "runtime": False,
    },
    {
        "name": "Noto Serif SC v2.003 (Static OTF)",
        "url": "https://github.com/notofonts/noto-cjk/releases/download/Serif2.003/14_NotoSerifSC.zip",
        "dest": "fonts/noto-serif-sc/14_NotoSerifSC.zip",
        "unzip": True,
        "keep_files": ["NotoSerifSC-Regular.otf"],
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
        "keep_files": ["Jigmo.ttf", "Jigmo2.ttf", "Jigmo3.ttf"],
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
    {
        "name": "Chinese Xinhua Dictionary (16k+ Chinese definitions & Shuowen etymology)",
        "url": "https://raw.githubusercontent.com/pwxcoo/chinese-xinhua/master/data/word.json",
        "dest": "raw/xinhua_word.json",
        "unzip": False,
    },
    {
        "name": "Shuowen Seal Script (11k+ Xiaozhuan, Kaiyuan OFL + CNS11643 OGDL)",
        "url": "https://github.com/Ivan666jjj/xiaozhuan-ime/releases/download/v1.0.3/xiaozhuan-ime-Rime-v1.0.3.zip",
        "dest": "fonts/calligraphy/xiaozhuan-ime-Rime-v1.0.3.zip",
        "unzip": True,
        "keep_files": ["ShuowenSeal.ttf"],
    },
    {
        "name": "UnYetgul Clerical Script (Lishu, GPL v2)",
        "url": "https://mirrors.ctan.org/fonts/unfonts-extra/UnYetgul.ttf",
        "dest": "fonts/calligraphy/UnYetgul.ttf",
        "unzip": False,
    },
    {
        "name": "Ma Shan Zheng Regular Brush Script (Kaishu, SIL OFL)",
        "url": "https://raw.githubusercontent.com/google/fonts/main/ofl/mashanzheng/MaShanZheng-Regular.ttf",
        "dest": "fonts/calligraphy/MaShanZheng-Regular.ttf",
        "unzip": False,
    },
    {
        "name": "Zhi Mang Xing Running Script (Xingshu, SIL OFL)",
        "url": "https://raw.githubusercontent.com/google/fonts/main/ofl/zhimangxing/ZhiMangXing-Regular.ttf",
        "dest": "fonts/calligraphy/ZhiMangXing-Regular.ttf",
        "unzip": False,
    },
    {
        "name": "Liu Jian Mao Cao Cursive Script (Caoshu, SIL OFL)",
        "url": "https://raw.githubusercontent.com/google/fonts/main/ofl/liujianmaocao/LiuJianMaoCao-Regular.ttf",
        "dest": "fonts/calligraphy/LiuJianMaoCao-Regular.ttf",
        "unzip": False,
    },
    {
        "name": "Oracular Shang Oracle Bone Script (Jiaguwen, SIL OFL 1.1)",
        "url": "https://oracular.azurewebsites.net/fonts/default/Oracular-Regular.woff",
        "dest": "fonts/calligraphy/Oracular-Regular.woff",
        "unzip": False,
        "postprocess": "subset_oracular",
        "final_dest": "fonts/calligraphy/Oracular-Regular.ttf",
    },
    {
        "name": "JFZSKSealScript Zhongshan Bronze Script v3 (Jinwen, SIL OFL 1.1)",
        "url": "https://raw.githubusercontent.com/SuperMate-Ai/JFZSKSealScript/main/fonts/JFZSKSealScript_V3.ttf",
        "dest": "fonts/calligraphy/JFZSKSealScript.ttf",
        "unzip": False,
        "postprocess": "normalize_bronze_metrics",
    },
    {
        "name": "Make Me a Hanzi Stroke Order Graphics (9,574 chars, Arphic PL)",
        "url": "https://raw.githubusercontent.com/skishore/makemeahanzi/master/graphics.txt",
        "dest": "raw/makemeahanzi_graphics.txt",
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
    with urllib.request.urlopen(req, timeout=180) as resp, tmp.open("wb") as fh:
        shutil.copyfileobj(resp, fh)
    tmp.replace(target)
    print(f"  [done] {target.relative_to(ROOT)} ({target.stat().st_size / 1048576:.1f} MB)")


def extract_zip(zip_path: Path, keep_files: list[str] | None, runtime_only: bool) -> None:
    dest_dir = zip_path.parent
    with zipfile.ZipFile(zip_path, "r") as zf:
        if runtime_only and keep_files:
            wanted = set(keep_files)
            for member in zf.infolist():
                base = Path(member.filename).name
                if base in wanted and not member.is_dir():
                    out_file = dest_dir / base
                    with zf.open(member) as src, out_file.open("wb") as dst:
                        shutil.copyfileobj(src, dst)
                    print(f"  [keep] {out_file.relative_to(ROOT)}")
        else:
            zf.extractall(dest_dir)
            # Flatten SubsetOTF/SC if present (Noto Serif SC zip layout)
            nested = dest_dir / "SubsetOTF" / "SC"
            if nested.is_dir():
                for otf in nested.glob("*.otf"):
                    otf.replace(dest_dir / otf.name)
                shutil.rmtree(dest_dir / "SubsetOTF", ignore_errors=True)
    if runtime_only:
        zip_path.unlink(missing_ok=True)


def run_postprocess(kind: str, src: Path, final_dest: Path | None) -> None:
    if kind == "subset_oracular":
        out = final_dest or src.with_suffix(".ttf")
        if out.is_file() and out.stat().st_size > 0:
            src.unlink(missing_ok=True)
            return
        from fontTools.subset import main as subset_main

        subset_main([
            str(src),
            "--unicodes=U+3400-9FFF,U+F900-FAFF,U+20000-3FFFF",
            f"--output-file={out}",
            "--no-hinting",
            "--drop-tables+=DSIG",
        ])
        src.unlink(missing_ok=True)
        print(f"  [subset] {out.relative_to(ROOT)} ({out.stat().st_size / 1048576:.2f} MB)")
    elif kind == "normalize_bronze_metrics":
        from fontTools.ttLib import TTFont

        tt = TTFont(src)
        if tt["OS/2"].sTypoAscender > 1200:
            tt["OS/2"].sTypoAscender = 1040
            tt["OS/2"].sTypoDescender = -352
            tt["OS/2"].usWinAscent = 1060
            tt["OS/2"].usWinDescent = 352
            tt["hhea"].ascent = 1060
            tt["hhea"].descent = -352
            tt.save(src)
            print(f"  [metrics] normalized {src.relative_to(ROOT)}")
        tt.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch OmniHan open-source fonts and dictionaries.")
    parser.add_argument(
        "--runtime-only",
        action="store_true",
        help="Keep only minimal runtime font binaries and remove downloaded font zip archives.",
    )
    args = parser.parse_args()

    for item in ASSETS:
        if args.runtime_only and item.get("runtime") is False:
            continue
        name = str(item["name"])
        url = str(item["url"])
        dest = DATA_DIR / str(item["dest"])
        final_dest = DATA_DIR / str(item["final_dest"]) if item.get("final_dest") else None
        print(f"==> {name}")
        if final_dest and final_dest.is_file() and final_dest.stat().st_size > 0:
            print(f"  [skip] {final_dest.relative_to(ROOT)} already exists")
            continue
        download(url, dest)
        if item.get("unzip"):
            keep_files = item.get("keep_files")
            extract_zip(
                dest,
                keep_files=list(keep_files) if isinstance(keep_files, list) else None,
                runtime_only=args.runtime_only,
            )
        if item.get("postprocess"):
            run_postprocess(str(item["postprocess"]), dest, final_dest)
    print("All assets ready.")


if __name__ == "__main__":
    main()

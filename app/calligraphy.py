"""Seven-script Chinese character evolution service (Oracle, Bronze, Seal, Clerical, Regular, Running, Cursive).

Inspects the actual font cmap tables via fontTools so each script either renders
using a verified glyph (with intelligent Traditional/Simplified variant fallback
tagged explicitly) or honestly marks the script as unavailable (never falling
back silently to modern sans-serif).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont


@dataclass(frozen=True)
class ScriptSpec:
    key: str
    label: str
    era: str
    font_family: str
    font_relpath: str
    font_name: str
    fallback_family: str = ""
    fallback_relpath: str = ""
    fallback_name: str = ""
    prefer_traditional: bool = False


SCRIPT_SPECS: tuple[ScriptSpec, ...] = (
    ScriptSpec(
        key="oracle",
        label="甲骨",
        era="商 · 殷墟",
        font_family="OmniCalligOracle",
        font_relpath="calligraphy/Oracular-Regular.ttf",
        font_name="镜原甲骨 Oracular (SIL OFL)",
        prefer_traditional=True,
    ),
    ScriptSpec(
        key="bronze",
        label="金文",
        era="周 · 中山王",
        font_family="OmniCalligBronze",
        font_relpath="calligraphy/JFZSKSealScript.ttf",
        font_name="敬峰中山王篆 JFZSKSealScript (SIL OFL)",
        prefer_traditional=False,
    ),
    ScriptSpec(
        key="seal",
        label="篆书",
        era="秦 · 小篆",
        font_family="OmniCalligSeal",
        font_relpath="calligraphy/ShuowenSeal.ttf",
        font_name="说文小篆 (开元小篆 / 全字库)",
        prefer_traditional=True,
    ),
    ScriptSpec(
        key="clerical",
        label="隶书",
        era="汉 · 古隶",
        font_family="OmniCalligClerical",
        font_relpath="calligraphy/UnYetgul.ttf",
        font_name="古隶 UnYetgul",
        prefer_traditional=True,
    ),
    ScriptSpec(
        key="regular",
        label="楷书",
        era="唐 · 楷法",
        font_family="OmniCalligRegular",
        font_relpath="calligraphy/MaShanZheng-Regular.ttf",
        font_name="钟齐马善政毛笔楷书",
        fallback_family="OmniWenKai",
        fallback_relpath="lxgw-wenkai/LXGWWenKai-Regular.ttf",
        fallback_name="霞鹜文楷",
        prefer_traditional=False,
    ),
    ScriptSpec(
        key="running",
        label="行书",
        era="晋 · 行书",
        font_family="OmniCalligRunning",
        font_relpath="calligraphy/ZhiMangXing-Regular.ttf",
        font_name="钟齐志莽行书",
        prefer_traditional=False,
    ),
    ScriptSpec(
        key="cursive",
        label="草书",
        era="唐 · 毛草",
        font_family="OmniCalligCursive",
        font_relpath="calligraphy/LiuJianMaoCao-Regular.ttf",
        font_name="钟齐流江毛草",
        prefer_traditional=False,
    ),
)


class CalligraphyService:
    """Checks real glyph coverage across the 7 Chinese script evolution fonts."""

    def __init__(self, fonts_dir: Path) -> None:
        self.fonts_dir = fonts_dir
        self._cmaps: dict[str, set[int]] = {}
        self._loaded = False

    def _load_cmap(self, relpath: str) -> set[int]:
        if not relpath:
            return set()
        if relpath in self._cmaps:
            return self._cmaps[relpath]
        fpath = self.fonts_dir / relpath
        if not fpath.is_file():
            self._cmaps[relpath] = set()
            return set()
        try:
            tt = TTFont(fpath, lazy=True)
            cmap = set((tt.getBestCmap() or {}).keys())
            tt.close()
        except Exception:
            cmap = set()
        self._cmaps[relpath] = cmap
        return cmap

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        for spec in SCRIPT_SPECS:
            self._load_cmap(spec.font_relpath)
            if spec.fallback_relpath:
                self._load_cmap(spec.fallback_relpath)

    def stats(self) -> dict[str, Any]:
        self._ensure_loaded()
        scripts = []
        ready = 0
        for spec in SCRIPT_SPECS:
            primary = self._cmaps.get(spec.font_relpath, set())
            fallback = self._cmaps.get(spec.fallback_relpath, set()) if spec.fallback_relpath else set()
            count = len(primary | fallback)
            if count > 0:
                ready += 1
            scripts.append({"key": spec.key, "label": spec.label, "glyphs": count})
        return {"ready": ready, "total": len(SCRIPT_SPECS), "scripts": scripts}

    def resolve_for_char(self, char_info: dict[str, Any]) -> list[dict[str, Any]]:
        """Return 5-script display descriptors for a dictionary character record."""
        self._ensure_loaded()
        ch = str(char_info.get("char", ""))
        if not ch:
            return []
        ch = ch[0]
        trad_list = [c for c in (char_info.get("traditional") or []) if c and c != ch]
        simp_list = [c for c in (char_info.get("simplified") or []) if c and c != ch]
        var_list = [c for c in (char_info.get("variants") or []) if c and c != ch]

        results: list[dict[str, Any]] = []
        for spec in SCRIPT_SPECS:
            # Ordered candidate list: exact char first; then trad/simp by historical affinity
            candidates: list[tuple[str, str]] = [(ch, "")]
            if spec.prefer_traditional:
                candidates.extend((c, "繁") for c in trad_list)
                candidates.extend((c, "简") for c in simp_list)
            else:
                candidates.extend((c, "简") for c in simp_list)
                candidates.extend((c, "繁") for c in trad_list)
            candidates.extend((c, "异") for c in var_list)

            primary_cmap = self._cmaps.get(spec.font_relpath, set())
            fallback_cmap = self._cmaps.get(spec.fallback_relpath, set()) if spec.fallback_relpath else set()

            chosen_char = ""
            chosen_via = ""
            chosen_family = spec.font_family
            chosen_font_name = spec.font_name

            # 1. Exact character match first (primary font, then fallback font)
            if ord(ch) in primary_cmap:
                chosen_char = ch
            elif ord(ch) in fallback_cmap:
                chosen_char = ch
                chosen_family = spec.fallback_family
                chosen_font_name = spec.fallback_name
            else:
                # 2. Historical variant fallback (Trad/Simp/Variant)
                for cand_ch, via in candidates[1:]:
                    if ord(cand_ch) in primary_cmap:
                        chosen_char = cand_ch
                        chosen_via = via
                        break
                if not chosen_char and fallback_cmap:
                    for cand_ch, via in candidates[1:]:
                        if ord(cand_ch) in fallback_cmap:
                            chosen_char = cand_ch
                            chosen_via = via
                            chosen_family = spec.fallback_family
                            chosen_font_name = spec.fallback_name
                            break

            results.append(
                {
                    "key": spec.key,
                    "label": spec.label,
                    "era": spec.era,
                    "available": bool(chosen_char),
                    "display_char": chosen_char,
                    "via": chosen_via,
                    "font_family": chosen_family,
                    "font_name": chosen_font_name,
                }
            )
        return results

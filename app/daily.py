"""Curated Daily Character & 7-Script Calligraphy Strip Renderer for OmniHan + Xiaomi TV."""

from __future__ import annotations

import hashlib
import io
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from app.calligraphy import CalligraphyService
from app.dictionary import DictionaryService

TZ_CST = timezone(timedelta(hours=8))

# Curated culturally iconic characters that have rich Shuowen etymology AND full/near-full 7-script coverage
CURATED_DAILY_CHARS: list[tuple[str, str]] = [
    ("明", "日月相照，窗月通明。甲骨文左日右月，小篆从囧从月，寓意光明澄澈。"),
    ("龍", "华夏图腾，鳞虫之长。甲骨文作头顶辛冠、蜿蜒升腾之神兽象形。"),
    ("山", "象三峰并峙之形。甲骨、金文皆勾勒群峰绵延，稳重如岳。"),
    ("水", "象众水并流、中有微阳之气。商周字形灵动蜿蜒，如川流不息。"),
    ("日", "实也，太阳之精不亏。甲骨文作圆或方框中一点，象征光明恒久。"),
    ("月", "阙也，太阴之精。象半月弯钩之形，历三千年演进仍存新月神韵。"),
    ("木", "冒也，冒地而生。上象枝叶舒展，下象根须深扎，草木生生不息。"),
    ("火", "燬也，南方之行，炎而上。象火焰腾跃之形，照亮文明蒙昧。"),
    ("馬", "怒也，武也。甲骨文长鬃大目四足俱全，小篆化繁为简而神采犹存。"),
    ("鳥", "长尾禽总名也。甲骨金文勾勒冠羽爪尾，宛若飞禽跃然纸上。"),
    ("魚", "水虫也，象形。从甲骨鳞鳍到草书一笔挥就，尽显游鱼灵动。"),
    ("車", "舆轮之总名。甲骨文俯瞰车辕、车厢与双轮，堪称上古工程简图。"),
    ("王", "天下所归往也。三横贯以一竖，董仲舒谓参通天地人者谓之王。"),
    ("天", "颠也，至高无上。甲骨文作人形之上突出头顶，引申为苍穹天道。"),
    ("道", "所行道也。金文从辵从首，本义通达之途，引申为天地自然之理。"),
    ("德", "升也，外得于人，内得于己。古文从彳从直从心，寓意行直心正。"),
    ("和", "相应也，以乐声调谐为本义。万物并育而不相害，和而不同。"),
    ("中", "内也，本义建旗于军中。不偏不倚，允执厥中。"),
    ("心", "人心，土藏，在身之中。甲骨文宛如心脏轮廓，引申为思想与情志。"),
    ("人", "天地之性最贵者也。甲骨文作侧立垂臂之形，一撇一捺相互支撑。"),
    ("文", "错画也，象交文。本义纹理纹身，引申为文章礼乐与千年文脉。"),
    ("書", "箸也，以聿（毛笔）著于竹帛。承载华夏文明绵延不绝。"),
    ("樂", "五声八音总名。甲骨文象丝弦张于木架，乐由心生，与药同源。"),
    ("福", "祐也。甲骨文象双手捧酒尊献于祭台，祈愿丰足安康。"),
    ("壽", "久也。金文结构繁复典雅，绵延如田畴沟洫，寓长久安泰。"),
    ("安", "静也，从女在宀下。室中有家，心有所归，是为安宁。"),
    ("家", "居也，从宀豭省声。屋檐之下烟火可亲，乃中国人精神原乡。"),
    ("春", "推也，从艸屯，从日，草春时生也。万物苏醒，生机勃发。"),
    ("秋", "禾谷熟也。甲骨文象秋虫与禾火，寓意岁物丰成、天高气清。"),
    ("風", "八风也，风动虫生。古文以神鸟凤凰借代无形之风，气象万千。"),
    ("雨", "水从云下也。甲骨文一横象天穹，下作雨滴纷落，形象直观。"),
    ("雲", "山川气也。甲骨文作「云」象卷曲云气，后加雨头更显飘逸。"),
    ("竹", "冬生草也，象形。如两枝竹叶低垂摇曳，清峻虚心，君子之风。"),
    ("玉", "石之美有五德者。象三玉连贯于丝绳，温润而泽，君子比德于玉。"),
    ("金", "五色金也，黄为之长。金文象矿脉藏于土中，经火炼而成器。"),
    ("鼎", "三足两耳，和五味之宝器也。象青铜重器之形，一言九鼎，庄重巍然。"),
    ("門", "闻也，从二户，象形。双扇对开，登堂入室，开合有度。"),
    ("舟", "船也，古者共鼓货狄刳木为舟。甲骨文宛如一叶扁舟渡江河。"),
    ("光", "明也，从火在人上。高举火炬照亮前路，光明磊落。"),
    ("萬", "虫也，象蝎形，假借为千百之万。古人以繁盛之形寄托万象更新。"),
]

CURATED_NOTES = {ch: note for ch, note in CURATED_DAILY_CHARS}


def pick_daily_char(date_str: str = "", char_override: str = "", offset: int = 0) -> tuple[str, str, str]:
    """Return (char, date_label, cultural_note)."""
    if not date_str:
        date_str = datetime.now(TZ_CST).strftime("%Y-%m-%d")

    if char_override.strip():
        ch = char_override.strip()[0]
        return ch, date_str, CURATED_NOTES.get(ch, "")

    digest = int(hashlib.sha256(date_str.encode("utf-8")).hexdigest()[:8], 16)
    idx = (digest + offset) % len(CURATED_DAILY_CHARS)
    ch, note = CURATED_DAILY_CHARS[idx]
    return ch, date_str, note


def build_daily_payload(
    dict_svc: DictionaryService,
    callig_svc: CalligraphyService,
    *,
    date_str: str = "",
    char_override: str = "",
    offset: int = 0,
) -> dict[str, Any]:
    ch, date_label, note = pick_daily_char(date_str=date_str, char_override=char_override, offset=offset)
    info = dict_svc.lookup_char(ch)
    if not info:
        info = {"char": ch, "hex": f"U+{ord(ch):04X}", "pinyin": "", "zh_explanation": ""}
    scripts = callig_svc.resolve_for_char(info)

    zh_expl = (info.get("zh_explanation") or "").strip()
    zh_brief = ""
    if zh_expl:
        lines = [ln.strip() for ln in zh_expl.splitlines() if ln.strip()]
        zh_brief = " ".join(lines[:3])
        if len(zh_brief) > 160:
            zh_brief = zh_brief[:159] + "…"

    ids_readable = info.get("ids_readable") or []
    structure_text = ""
    if ids_readable:
        first = ids_readable[0]
        parts = " + ".join(first.get("parts") or [])
        structure_text = f"{first.get('structure', '')}（{parts}）" if parts else first.get("structure", "")

    return {
        "date": date_label,
        "char": info["char"],
        "hex": info.get("hex", ""),
        "block": info.get("block", ""),
        "pinyin": info.get("pinyin", ""),
        "cantonese": info.get("cantonese", ""),
        "radical_char": info.get("radical_char", ""),
        "total_strokes": info.get("total_strokes"),
        "structure": structure_text,
        "cultural_note": note,
        "zh_brief": zh_brief,
        "definition": info.get("definition", ""),
        "scripts": scripts,
        "curated_total": len(CURATED_DAILY_CHARS),
    }


def _load_pil_font(fonts_dir: Path, relpath: str, size: int) -> ImageFont.FreeTypeFont:
    p = fonts_dir / relpath
    if p.is_file():
        try:
            return ImageFont.truetype(str(p), size)
        except Exception:
            pass
    for fallback in (
        "noto-sans-sc/NotoSansSC-Regular.otf",
        "lxgw-wenkai/LXGWWenKai-Regular.ttf",
        "plangothic/PlangothicP1-Regular.ttf",
    ):
        fp = fonts_dir / fallback
        if fp.is_file():
            try:
                return ImageFont.truetype(str(fp), size)
            except Exception:
                pass
    return ImageFont.load_default()


def _draw_centered_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    cx: float,
    cy: float,
    fill: tuple[int, int, int, int] | str,
) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x = cx - tw / 2 - bbox[0]
    y = cy - th / 2 - bbox[1]
    draw.text((x, y), text, font=font, fill=fill)


def render_evolution_strip_png(
    fonts_dir: Path,
    scripts: list[dict[str, Any]],
    *,
    theme: str = "dark",
) -> bytes:
    """Render a crisp 1400x260 PNG of the 7-script Chinese character evolution strip.

    Pre-rendering with Pillow guarantees pixel-perfect Oracle/Bronze/Seal/Clerical/Regular/Running/Cursive
    glyphs on low-spec/older browsers such as Xiaomi TV Android 6.0 TV Bro without remote font loading.
    """
    w, h = 1400, 260
    is_dark = theme != "light"
    bg = (16, 20, 28, 255) if is_dark else (246, 243, 236, 255)
    card_bg = (26, 32, 44, 255) if is_dark else (255, 253, 249, 255)
    card_border = (52, 62, 82, 255) if is_dark else (227, 219, 205, 255)
    glyph_color = (244, 236, 220, 255) if is_dark else (30, 28, 26, 255)
    oracle_accent = (229, 169, 59, 255) if is_dark else (184, 59, 42, 255)
    label_color = (229, 169, 59, 255) if is_dark else (30, 28, 26, 255)
    era_color = (148, 163, 184, 255) if is_dark else (108, 101, 92, 255)
    missing_color = (100, 112, 130, 255) if is_dark else (160, 150, 138, 255)
    badge_bg = (184, 59, 42, 230)
    badge_fg = (255, 253, 249, 255)

    img = Image.new("RGBA", (w, h), bg)
    draw = ImageDraw.Draw(img)

    n = max(1, len(scripts))
    pad_x = 16
    gap = 14
    card_w = (w - pad_x * 2 - gap * (n - 1)) / n
    card_y0, card_y1 = 12, h - 12

    ui_bold = _load_pil_font(fonts_dir, "noto-sans-sc/NotoSansSC-Bold.otf", 22)
    ui_small = _load_pil_font(fonts_dir, "noto-sans-sc/NotoSansSC-Regular.otf", 16)
    ui_badge = _load_pil_font(fonts_dir, "noto-sans-sc/NotoSansSC-Bold.otf", 14)

    family_to_relpath = {
        "OmniCalligOracle": "calligraphy/Oracular-Regular.ttf",
        "OmniCalligBronze": "calligraphy/JFZSKSealScript.ttf",
        "OmniCalligSeal": "calligraphy/ShuowenSeal.ttf",
        "OmniCalligClerical": "calligraphy/UnYetgul.ttf",
        "OmniCalligRegular": "calligraphy/MaShanZheng-Regular.ttf",
        "OmniWenKai": "lxgw-wenkai/LXGWWenKai-Regular.ttf",
        "OmniCalligRunning": "calligraphy/ZhiMangXing-Regular.ttf",
        "OmniCalligCursive": "calligraphy/LiuJianMaoCao-Regular.ttf",
    }

    for idx, sc in enumerate(scripts):
        x0 = int(round(pad_x + idx * (card_w + gap)))
        x1 = int(round(x0 + card_w))
        cx = (x0 + x1) / 2

        draw.rounded_rectangle(
            [x0, card_y0, x1, card_y1],
            radius=16,
            fill=card_bg,
            outline=oracle_accent if idx in (0, 1) and sc.get("available") else card_border,
            width=2,
        )

        # Subtle mizige crosslines in glyph zone
        g_cy = 104
        line_col = (44, 52, 68, 160) if is_dark else (232, 224, 210, 180)
        draw.line([(x0 + 26, g_cy), (x1 - 26, g_cy)], fill=line_col, width=1)
        draw.line([(cx, card_y0 + 20), (cx, 174)], fill=line_col, width=1)

        if sc.get("available") and sc.get("display_char"):
            rel = family_to_relpath.get(sc.get("font_family", ""), "")
            # Bronze script is tall & slender; slightly adjust size for optical harmony
            gsize = 86 if sc.get("key") == "bronze" else (90 if sc.get("key") == "oracle" else 96)
            gfont = _load_pil_font(fonts_dir, rel, gsize)
            _draw_centered_text(draw, sc["display_char"], gfont, cx, g_cy, glyph_color)

            via = sc.get("via") or ""
            if via:
                bx1, by0 = x1 - 10, card_y0 + 10
                bx0, by1 = bx1 - 28, by0 + 24
                draw.rounded_rectangle([bx0, by0, bx1, by1], radius=6, fill=badge_bg)
                _draw_centered_text(draw, via, ui_badge, (bx0 + bx1) / 2, (by0 + by1) / 2, badge_fg)
        else:
            _draw_centered_text(draw, "未收录", ui_small, cx, g_cy, missing_color)

        _draw_centered_text(draw, sc.get("label", ""), ui_bold, cx, 198, label_color)
        _draw_centered_text(draw, sc.get("era", ""), ui_small, cx, 226, era_color)

        # Evolution arrow between cards
        if idx < n - 1:
            ax = x1 + gap / 2
            _draw_centered_text(draw, "›", ui_bold, ax, g_cy, era_color)

    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG", optimize=True)
    return buf.getvalue()

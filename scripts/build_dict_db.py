#!/usr/bin/env python3
"""Build the offline OmniHan SQLite dictionary from Unihan.zip, IDS.TXT, and Xinhua JSON."""

from __future__ import annotations

import io
import json
import re
import sqlite3
import unicodedata
import zipfile
import zlib
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "omnihan.db"

# 214 Kangxi Radicals (index 1..214)
KANGXI_RADICALS = (
    "",
    "一", "丨", "丶", "丿", "乙", "亅", "二", "亠", "人", "儿",
    "入", "八", "冂", "冖", "冫", "几", "凵", "刀", "力", "勹",
    "匕", "匚", "匸", "十", "卜", "卩", "厂", "厶", "又", "口",
    "囗", "土", "士", "夂", "夊", "夕", "大", "女", "子", "宀",
    "寸", "小", "尢", "尸", "屮", "山", "巛", "工", "己", "巾",
    "干", "幺", "广", "廴", "廾", "弋", "弓", "彐", "彡", "彳",
    "心", "戈", "戶", "手", "支", "攴", "文", "斗", "斤", "方",
    "无", "日", "曰", "月", "木", "欠", "止", "歹", "殳", "毋",
    "比", "毛", "氏", "气", "水", "火", "爪", "父", "爻", "爿",
    "片", "牙", "牛", "犬", "玄", "玉", "瓜", "瓦", "甘", "生",
    "用", "田", "疋", "疒", "癶", "白", "皮", "皿", "目", "矛",
    "矢", "石", "示", "禸", "禾", "穴", "立", "竹", "米", "糸",
    "缶", "网", "羊", "羽", "老", "而", "耒", "耳", "聿", "肉",
    "臣", "自", "至", "臼", "舌", "舛", "舟", "艮", "色", "艸",
    "虍", "虫", "血", "行", "衣", "襾", "見", "角", "言", "谷",
    "豆", "豕", "豸", "貝", "赤", "走", "足", "身", "車", "辛",
    "辰", "辵", "邑", "酉", "釆", "里", "金", "長", "門", "阜",
    "隶", "隹", "雨", "靑", "非", "面", "革", "韋", "韭", "音",
    "頁", "風", "飛", "食", "首", "香", "馬", "骨", "高", "髟",
    "鬥", "鬯", "鬲", "鬼", "魚", "鳥", "鹵", "鹿", "麥", "麻",
    "黃", "黍", "黑", "黹", "黽", "鼎", "鼓", "鼠", "鼻", "齊",
    "齒", "龍", "龜", "龠",
)

CJK_BLOCKS: list[tuple[int, int, str]] = [
    (0x4E00, 0x9FFF, "CJK Unified Ideographs (基本区)"),
    (0x3400, 0x4DBF, "CJK Extension A (扩展A)"),
    (0x20000, 0x2A6DF, "CJK Extension B (扩展B)"),
    (0x2A700, 0x2B73F, "CJK Extension C (扩展C)"),
    (0x2B740, 0x2B81F, "CJK Extension D (扩展D)"),
    (0x2B820, 0x2CEAF, "CJK Extension E (扩展E)"),
    (0x2CEB0, 0x2EBEF, "CJK Extension F (扩展F)"),
    (0x30000, 0x3134F, "CJK Extension G (扩展G)"),
    (0x31350, 0x323AF, "CJK Extension H (扩展H)"),
    (0x2EBF0, 0x2EE5F, "CJK Extension I (扩展I)"),
    (0x323B0, 0x3347F, "CJK Extension J (扩展J)"),
    (0xF900, 0xFAFF, "CJK Compatibility Ideographs (兼容区)"),
    (0x2F800, 0x2FA1F, "CJK Compatibility Supplement (兼容补充)"),
]

VARIANT_CP_RE = re.compile(r"U\+([0-9A-F]{4,6})")
HANYU_PINYIN_RE = re.compile(r"[0-9.,]+:([^\s]+)")
IDS_TAG_RE = re.compile(r"\[[^\]]*\]")
# Complete set of Unicode Ideographic Description Characters (U+2FF0..U+2FFF + U+31EF)
IDC_CHARS = set("⿰⿱⿲⿳⿴⿵⿶⿷⿸⿹⿺⿻⿼⿽⿾⿿㇯")
MULTI_BLANK_RE = re.compile(r"\n{3,}")
MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")


def cjk_block_name(cp: int) -> str:
    for start, end, name in CJK_BLOCKS:
        if start <= cp <= end:
            return name
    return "Other CJK / Ideograph"


def strip_diacritics(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text)
    cleaned = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    return cleaned.replace("ü", "v").replace("Ü", "v").lower()


def parse_variants(raw: str) -> list[str]:
    chars: list[str] = []
    for hex_cp in VARIANT_CP_RE.findall(raw):
        ch = chr(int(hex_cp, 16))
        if ch not in chars:
            chars.append(ch)
    return chars


def parse_pinyin(fields: dict[str, str]) -> tuple[str, str]:
    """Return (display_pinyin, ascii_search_tokens)."""
    readings: list[str] = []
    if "kMandarin" in fields:
        for tok in fields["kMandarin"].split():
            if tok not in readings:
                readings.append(tok)
    if "kHanyuPinyin" in fields:
        for match in HANYU_PINYIN_RE.findall(fields["kHanyuPinyin"]):
            for tok in match.split(","):
                if tok and tok not in readings:
                    readings.append(tok)
    if not readings and "kXHC1983" in fields:
        for part in fields["kXHC1983"].split():
            if ":" in part:
                tok = part.split(":", 1)[1]
                if tok and tok not in readings:
                    readings.append(tok)
    display = ", ".join(readings)
    ascii_tokens = " ".join(sorted({strip_diacritics(r) for r in readings if r}))
    return display, ascii_tokens


def parse_radical_strokes(fields: dict[str, str]) -> tuple[int | None, str, int | None, int | None]:
    rad_num: int | None = None
    rad_char = ""
    add_strokes: int | None = None
    total_strokes: int | None = None

    rs = fields.get("kRSUnicode", "")
    if rs:
        first = rs.split()[0]
        parts = first.split(".")
        if len(parts) == 2:
            try:
                rad_num = int(parts[0].rstrip("'"))
                if 1 <= rad_num < len(KANGXI_RADICALS):
                    rad_char = KANGXI_RADICALS[rad_num]
                add_strokes = int(parts[1])
            except ValueError:
                pass

    ts = fields.get("kTotalStrokes", "")
    if ts:
        try:
            total_strokes = int(ts.split()[0])
        except ValueError:
            pass

    return rad_num, rad_char, add_strokes, total_strokes


def clean_zh_text(raw: str, max_len: int = 1200) -> str:
    if not raw:
        return ""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    lines = [MULTI_SPACE_RE.sub(" ", ln).strip() for ln in text.split("\n")]
    joined = "\n".join(ln for ln in lines if ln)
    joined = MULTI_BLANK_RE.sub("\n\n", joined).strip()
    if len(joined) > max_len:
        joined = joined[:max_len].rstrip() + "…"
    return joined


def load_xinhua(xinhua_path: Path) -> dict[int, str]:
    zh_map: dict[int, str] = {}
    if not xinhua_path.exists():
        print(f"  [warn] {xinhua_path} not found, skipping Chinese definitions")
        return zh_map
    print(f"  [parse] {xinhua_path.name}")
    entries = json.loads(xinhua_path.read_text(encoding="utf-8"))
    for entry in entries:
        word = str(entry.get("word", "")).strip()
        oldword = str(entry.get("oldword", "")).strip()
        expl = clean_zh_text(str(entry.get("explanation", "")))
        if not expl:
            expl = clean_zh_text(str(entry.get("more", "")), max_len=800)
        if not expl:
            continue
        if len(word) == 1:
            cp = ord(word)
            if cp not in zh_map or len(expl) > len(zh_map[cp]):
                zh_map[cp] = expl
        if len(oldword) == 1 and oldword != word:
            ocp = ord(oldword)
            if ocp not in zh_map:
                zh_map[ocp] = expl
    print(f"  [info] loaded {len(zh_map):,} Chinese definitions")
    return zh_map


def load_unihan(unihan_zip: Path) -> dict[int, dict[str, str]]:
    wanted_files = {
        "Unihan_Readings.txt",
        "Unihan_IRGSources.txt",
        "Unihan_Variants.txt",
        "Unihan_DictionaryLikeData.txt",
        "Unihan_DictionaryIndices.txt",
    }
    wanted_keys = {
        "kMandarin",
        "kHanyuPinyin",
        "kXHC1983",
        "kCantonese",
        "kDefinition",
        "kRSUnicode",
        "kTotalStrokes",
        "kSimplifiedVariant",
        "kTraditionalVariant",
        "kSemanticVariant",
        "kZVariant",
        "kCompatibilityVariant",
        "kKangXi",
        "kCangjie",
        "kFourCornerCode",
        "kFrequency",
        "kGradeLevel",
    }
    data: dict[int, dict[str, str]] = defaultdict(dict)
    with zipfile.ZipFile(unihan_zip, "r") as zf:
        for fname in zf.namelist():
            if fname not in wanted_files:
                continue
            print(f"  [parse] {fname}")
            with zf.open(fname) as raw_fh:
                for line in io.TextIOWrapper(raw_fh, encoding="utf-8"):
                    if not line or line.startswith("#"):
                        continue
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) < 3:
                        continue
                    cp_str, key, val = parts[0], parts[1], parts[2]
                    if key not in wanted_keys or not cp_str.startswith("U+"):
                        continue
                    cp = int(cp_str[2:], 16)
                    data[cp][key] = val
    return data


def load_ids(ids_path: Path) -> dict[int, list[str]]:
    ids_map: dict[int, list[str]] = {}
    if not ids_path.exists():
        print(f"  [warn] {ids_path} not found, skipping IDS")
        return ids_map
    print(f"  [parse] {ids_path.name}")
    with ids_path.open("r", encoding="utf-8-sig") as fh:
        for line in fh:
            if not line or line.startswith("#"):
                continue
            parts = line.rstrip("\r\n").split("\t")
            if len(parts) < 3 or not parts[0].startswith("U+"):
                continue
            try:
                cp = int(parts[0][2:], 16)
            except ValueError:
                continue
            seqs: list[str] = []
            for seg in parts[2:]:
                seg = seg.strip()
                if not seg or seg.startswith("*"):
                    continue
                if seg.startswith("^"):
                    seg = seg[1:]
                seg = seg.split("$", 1)[0]
                seg = IDS_TAG_RE.sub("", seg).strip()
                if seg and seg not in seqs:
                    seqs.append(seg)
            if seqs:
                ids_map[cp] = seqs
    return ids_map


def extract_components(ids_seqs: list[str]) -> str:
    comps: list[str] = []
    for seq in ids_seqs:
        for ch in seq:
            if ch in IDC_CHARS or ch.isspace() or ch in "{}()[]0123456789?":
                continue
            if ch not in comps:
                comps.append(ch)
    return "".join(comps)


def load_strokes(strokes_path: Path) -> list[tuple[str, int, bytes]]:
    rows: list[tuple[str, int, bytes]] = []
    if not strokes_path.exists():
        print(f"  [warn] {strokes_path} not found, skipping stroke-order data")
        return rows
    print(f"  [parse] {strokes_path.name}")
    seen: set[str] = set()
    with strokes_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            ch = str(obj.get("character", "")).strip()
            strokes = obj.get("strokes") or []
            medians = obj.get("medians") or []
            if len(ch) != 1 or not strokes or ch in seen:
                continue
            seen.add(ch)
            blob = zlib.compress(
                json.dumps({"s": strokes, "m": medians}, separators=(",", ":")).encode("utf-8"),
                level=6,
            )
            rows.append((ch, len(strokes), blob))
    print(f"  [info] loaded {len(rows):,} stroke-order graphics")
    return rows


def build_db(
    unihan_zip: Path,
    ids_path: Path,
    xinhua_path: Path,
    strokes_path: Path,
    db_path: Path,
) -> None:
    unihan = load_unihan(unihan_zip)
    ids_map = load_ids(ids_path)
    zh_map = load_xinhua(xinhua_path)
    stroke_rows = load_strokes(strokes_path)
    all_cps = sorted(set(unihan.keys()) | set(ids_map.keys()) | set(zh_map.keys()))
    print(f"==> Building SQLite database for {len(all_cps):,} characters...")

    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_db = db_path.with_suffix(".db.tmp")
    if tmp_db.exists():
        tmp_db.unlink()

    conn = sqlite3.connect(tmp_db)
    cur = conn.cursor()
    cur.executescript(
        """
        PRAGMA journal_mode = OFF;
        PRAGMA synchronous = OFF;
        PRAGMA temp_store = MEMORY;

        CREATE TABLE characters (
            codepoint INTEGER PRIMARY KEY,
            hex TEXT NOT NULL,
            char TEXT NOT NULL UNIQUE,
            block TEXT NOT NULL,
            pinyin TEXT DEFAULT '',
            pinyin_ascii TEXT DEFAULT '',
            cantonese TEXT DEFAULT '',
            definition TEXT DEFAULT '',
            zh_explanation TEXT DEFAULT '',
            radical_num INTEGER,
            radical_char TEXT DEFAULT '',
            additional_strokes INTEGER,
            total_strokes INTEGER,
            ids TEXT DEFAULT '',
            ids_components TEXT DEFAULT '',
            simplified TEXT DEFAULT '',
            traditional TEXT DEFAULT '',
            variants TEXT DEFAULT '',
            kangxi TEXT DEFAULT '',
            cangjie TEXT DEFAULT '',
            frequency INTEGER DEFAULT 99
        );

        CREATE INDEX idx_char ON characters(char);
        CREATE INDEX idx_hex ON characters(hex);
        CREATE INDEX idx_pinyin_ascii ON characters(pinyin_ascii);
        CREATE INDEX idx_radical ON characters(radical_num, total_strokes);
        CREATE INDEX idx_total_strokes ON characters(total_strokes);
        CREATE INDEX idx_frequency ON characters(frequency);

        CREATE TABLE strokes (
            char TEXT PRIMARY KEY,
            stroke_count INTEGER NOT NULL,
            data_zlib BLOB NOT NULL
        );
        """
    )

    rows = []
    for cp in all_cps:
        ch = chr(cp)
        fields = unihan.get(cp, {})
        ids_seqs = ids_map.get(cp, [])
        pinyin, pinyin_ascii = parse_pinyin(fields)
        rad_num, rad_char, add_strokes, total_strokes = parse_radical_strokes(fields)

        simp = "".join(parse_variants(fields.get("kSimplifiedVariant", "")))
        trad = "".join(parse_variants(fields.get("kTraditionalVariant", "")))
        other_vars: list[str] = []
        for vkey in ("kSemanticVariant", "kZVariant", "kCompatibilityVariant"):
            for vch in parse_variants(fields.get(vkey, "")):
                if vch != ch and vch not in other_vars:
                    other_vars.append(vch)

        # Fallback Chinese explanation from simplified/traditional variant if missing
        zh_expl = zh_map.get(cp, "")
        if not zh_expl:
            for ref in simp + trad:
                if ord(ref) in zh_map:
                    zh_expl = f"（参见「{ref}」）\n{zh_map[ord(ref)]}"
                    break

        freq = 99
        if "kFrequency" in fields:
            try:
                freq = int(fields["kFrequency"])
            except ValueError:
                pass
        elif 0x4E00 <= cp <= 0x9FFF:
            freq = 6

        rows.append(
            (
                cp,
                f"U+{cp:04X}",
                ch,
                cjk_block_name(cp),
                pinyin,
                pinyin_ascii,
                fields.get("kCantonese", ""),
                fields.get("kDefinition", ""),
                zh_expl,
                rad_num,
                rad_char,
                add_strokes,
                total_strokes,
                " | ".join(ids_seqs),
                extract_components(ids_seqs),
                simp,
                trad,
                "".join(other_vars),
                fields.get("kKangXi", ""),
                fields.get("kCangjie", ""),
                freq,
            )
        )

    cur.executemany(
        """
        INSERT INTO characters (
            codepoint, hex, char, block, pinyin, pinyin_ascii, cantonese,
            definition, zh_explanation, radical_num, radical_char, additional_strokes, total_strokes,
            ids, ids_components, simplified, traditional, variants, kangxi, cangjie, frequency
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    if stroke_rows:
        cur.executemany(
            "INSERT INTO strokes (char, stroke_count, data_zlib) VALUES (?, ?, ?)",
            stroke_rows,
        )
    conn.commit()
    cur.execute("VACUUM")
    conn.close()
    tmp_db.replace(db_path)
    print(
        f"==> Built {db_path} ({db_path.stat().st_size / 1048576:.1f} MB, "
        f"{len(rows):,} entries, {len(stroke_rows):,} stroke diagrams)"
    )


if __name__ == "__main__":
    build_db(
        RAW_DIR / "Unihan.zip",
        RAW_DIR / "IDS.TXT",
        RAW_DIR / "xinhua_word.json",
        RAW_DIR / "makemeahanzi_graphics.txt",
        DB_PATH,
    )

"""Offline SQLite dictionary service covering ~103k CJK characters (Unihan + IDS + Xinhua)."""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
import zlib
from pathlib import Path
from typing import Any

HEX_QUERY_RE = re.compile(r"^(?:U\+|0x)?([0-9A-Fa-f]{4,6})$")
IDC_LABELS: dict[str, str] = {
    "⿰": "左右结构",
    "⿱": "上下结构",
    "⿲": "左中右结构",
    "⿳": "上中下结构",
    "⿴": "全包围",
    "⿵": "上三包围",
    "⿶": "下三包围",
    "⿷": "左三包围",
    "⿸": "左上包围",
    "⿹": "右上包围",
    "⿺": "左下包围",
    "⿻": "重叠交错",
    "⿼": "右三包围",
    "⿽": "右下包围",
    "⿾": "水平翻转",
    "⿿": "旋转变形",
    "㇯": "笔画减省",
}
IDC_SET = set(IDC_LABELS.keys())


def _normalize_ascii_pinyin(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text)
    cleaned = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return cleaned.replace("ü", "v").replace("Ü", "v").lower().strip()


def _format_ids_readable(ids_list: list[str], char: str) -> list[dict[str, Any]]:
    """Convert raw IDS sequences like '⿰日月' into human-readable Chinese structure descriptions."""
    readable: list[dict[str, Any]] = []
    for seq in ids_list:
        if seq == char or not seq:
            continue
        first = seq[0]
        structure = IDC_LABELS.get(first, "复合结构")
        parts = [c for c in seq if c not in IDC_SET and not c.isspace() and c not in "{}()[]0123456789?"]
        readable.append(
            {
                "raw": seq,
                "structure": structure,
                "parts": parts,
            }
        )
    return readable


class DictionaryService:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._has_zh_col: bool | None = None
        self._has_strokes_tbl: bool | None = None
        self._stroke_chars: set[str] | None = None

    @property
    def available(self) -> bool:
        return self.db_path.is_file() and self.db_path.stat().st_size > 0

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    def _check_zh_col(self, conn: sqlite3.Connection) -> bool:
        if self._has_zh_col is None:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(characters)").fetchall()}
            self._has_zh_col = "zh_explanation" in cols
        return self._has_zh_col

    def _check_strokes_table(self, conn: sqlite3.Connection) -> bool:
        if self._has_strokes_tbl is None:
            row = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='strokes'"
            ).fetchone()
            self._has_strokes_tbl = row is not None
        return self._has_strokes_tbl

    def has_strokes(self, ch: str, variants: list[str] | None = None) -> bool:
        if not ch or not self.available:
            return False
        if self._stroke_chars is None:
            with self._connect() as conn:
                if self._check_strokes_table(conn):
                    self._stroke_chars = {r[0] for r in conn.execute("SELECT char FROM strokes").fetchall()}
                else:
                    self._stroke_chars = set()
        if ch[0] in self._stroke_chars:
            return True
        for v in variants or []:
            if v and v[0] in self._stroke_chars:
                return True
        return False

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        keys = set(row.keys())
        ids_raw = row["ids"] or ""
        ids_list = [s.strip() for s in ids_raw.split("|") if s.strip()]
        comp_chars = [c for c in (row["ids_components"] or "") if c not in IDC_SET]
        zh_expl = row["zh_explanation"] if "zh_explanation" in keys and row["zh_explanation"] else ""
        return {
            "char": row["char"],
            "codepoint": row["codepoint"],
            "hex": row["hex"],
            "block": row["block"],
            "pinyin": row["pinyin"] or "",
            "cantonese": row["cantonese"] or "",
            "definition": row["definition"] or "",
            "zh_explanation": zh_expl,
            "radical_num": row["radical_num"],
            "radical_char": row["radical_char"] or "",
            "additional_strokes": row["additional_strokes"],
            "total_strokes": row["total_strokes"],
            "ids": ids_list,
            "ids_readable": _format_ids_readable(ids_list, row["char"]),
            "ids_components": comp_chars,
            "simplified": list(row["simplified"] or ""),
            "traditional": list(row["traditional"] or ""),
            "variants": list(row["variants"] or ""),
            "kangxi": row["kangxi"] or "",
            "cangjie": row["cangjie"] or "",
            "frequency": row["frequency"],
        }

    def stats(self) -> dict[str, Any]:
        if not self.available:
            return {"available": False, "total": 0, "zh_total": 0, "stroke_total": 0, "blocks": []}
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM characters").fetchone()[0]
            zh_total = (
                conn.execute("SELECT COUNT(*) FROM characters WHERE zh_explanation != ''").fetchone()[0]
                if self._check_zh_col(conn)
                else 0
            )
            stroke_total = (
                conn.execute("SELECT COUNT(*) FROM strokes").fetchone()[0]
                if self._check_strokes_table(conn)
                else 0
            )
            blocks = [
                {"block": r["block"], "count": r["cnt"]}
                for r in conn.execute(
                    "SELECT block, COUNT(*) AS cnt FROM characters GROUP BY block ORDER BY cnt DESC"
                ).fetchall()
            ]
        return {
            "available": True,
            "total": total,
            "zh_total": zh_total,
            "stroke_total": stroke_total,
            "blocks": blocks,
        }

    def lookup_strokes(self, ch: str, fallback_chars: list[tuple[str, str]] | None = None) -> dict[str, Any] | None:
        """Return MakeMeAHanzi stroke SVG paths and medians for a character (with optional variant fallback)."""
        if not ch or not self.available:
            return None
        target = ch[0]
        candidates: list[tuple[str, str]] = [(target, "")]
        if fallback_chars:
            for fch, via in fallback_chars:
                if fch and fch[0] != target:
                    candidates.append((fch[0], via))
        with self._connect() as conn:
            if not self._check_strokes_table(conn):
                return None
            for cand_ch, via in candidates:
                row = conn.execute(
                    "SELECT char, stroke_count, data_zlib FROM strokes WHERE char = ?",
                    (cand_ch,),
                ).fetchone()
                if row:
                    payload = json.loads(zlib.decompress(row["data_zlib"]).decode("utf-8"))
                    return {
                        "char": row["char"],
                        "requested": target,
                        "via": via,
                        "count": row["stroke_count"],
                        "strokes": payload.get("s", []),
                        "medians": payload.get("m", []),
                    }
        return None

    def lookup_char(self, ch: str) -> dict[str, Any] | None:
        if not ch or not self.available:
            return None
        target = ch[0]
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM characters WHERE char = ?",
                (target,),
            ).fetchone()
        if row:
            return self._row_to_dict(row)
        cp = ord(target)
        return {
            "char": target,
            "codepoint": cp,
            "hex": f"U+{cp:04X}",
            "block": "Not in Unihan/IDS",
            "pinyin": "",
            "cantonese": "",
            "definition": "",
            "zh_explanation": "",
            "radical_num": None,
            "radical_char": "",
            "additional_strokes": None,
            "total_strokes": None,
            "ids": [],
            "ids_readable": [],
            "ids_components": [],
            "simplified": [],
            "traditional": [],
            "variants": [],
            "kangxi": "",
            "cangjie": "",
            "frequency": 99,
        }

    def lookup_many(self, chars: list[str]) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        if not chars or not self.available:
            return result
        unique = list(dict.fromkeys(c[0] for c in chars if c))
        placeholders = ",".join("?" for _ in unique)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM characters WHERE char IN ({placeholders})",
                unique,
            ).fetchall()
        for row in rows:
            result[row["char"]] = self._row_to_dict(row)
        return result

    def search(
        self,
        query: str,
        mode: str = "auto",
        strokes: int | None = None,
        limit: int = 40,
    ) -> dict[str, Any]:
        """Search by character, Unicode hex, pinyin, IDS components, or Chinese/English meaning."""
        if not self.available:
            return {"query": query, "mode": mode, "items": []}

        q = query.strip()
        if not q and strokes is None:
            return {"query": query, "mode": mode, "items": []}

        limit = max(1, min(limit, 100))
        with self._connect() as conn:
            has_zh = self._check_zh_col(conn)

            # 1. Exact single character
            if mode == "auto" and len(q) == 1 and ord(q) >= 0x2E80:
                row = conn.execute("SELECT * FROM characters WHERE char = ?", (q,)).fetchone()
                items = [self._row_to_dict(row)] if row else []
                comp_rows = conn.execute(
                    """
                    SELECT * FROM characters
                    WHERE ids_components LIKE ? AND char != ?
                    ORDER BY LENGTH(ids_components) ASC, frequency ASC, total_strokes ASC, codepoint ASC
                    LIMIT ?
                    """,
                    (f"%{q}%", q, max(0, limit - len(items))),
                ).fetchall()
                items.extend(self._row_to_dict(r) for r in comp_rows)
                return {"query": q, "mode": "char+ids", "items": items}

            # 2. Unicode codepoint query (e.g. U+30EDE or 20000)
            hex_match = HEX_QUERY_RE.match(q)
            if mode in ("auto", "unicode") and hex_match and (
                q.upper().startswith(("U+", "0X")) or any(c in "abcdefABCDEF" for c in q) or mode == "unicode"
            ):
                cp = int(hex_match.group(1), 16)
                row = conn.execute("SELECT * FROM characters WHERE codepoint = ?", (cp,)).fetchone()
                return {
                    "query": q,
                    "mode": "unicode",
                    "items": [self._row_to_dict(row)] if row else [],
                }

            # 3. Explicit definition search (supports both Chinese and English meanings)
            if mode == "definition":
                clauses = []
                params: list[Any] = []
                if q:
                    if has_zh:
                        clauses.append("(zh_explanation LIKE ? OR definition LIKE ?)")
                        params.extend([f"%{q}%", f"%{q}%"])
                    else:
                        clauses.append("definition LIKE ?")
                        params.append(f"%{q}%")
                if strokes is not None:
                    clauses.append("total_strokes = ?")
                    params.append(strokes)
                sql = (
                    "SELECT * FROM characters WHERE "
                    + " AND ".join(clauses)
                    + " ORDER BY frequency ASC, total_strokes ASC, codepoint ASC LIMIT ?"
                )
                params.append(limit)
                rows = conn.execute(sql, params).fetchall()
                return {
                    "query": q,
                    "mode": "definition",
                    "items": [self._row_to_dict(r) for r in rows],
                }

            # 4. IDS component search (multiple CJK components or explicit ids mode)
            non_idc_cjk = [c for c in q if ord(c) >= 0x2E80 and c not in IDC_SET]
            if mode == "ids" or (mode == "auto" and non_idc_cjk):
                clauses = []
                params = []
                if any(c in IDC_SET for c in q):
                    clauses.append("ids LIKE ?")
                    params.append(f"%{q}%")
                else:
                    for comp in non_idc_cjk:
                        clauses.append("ids_components LIKE ?")
                        params.append(f"%{comp}%")
                if strokes is not None:
                    clauses.append("total_strokes = ?")
                    params.append(strokes)
                if not clauses:
                    return {"query": q, "mode": "ids", "items": []}
                sql = (
                    "SELECT * FROM characters WHERE "
                    + " AND ".join(clauses)
                    + " ORDER BY LENGTH(ids_components) ASC, frequency ASC, total_strokes ASC, codepoint ASC LIMIT ?"
                )
                params.append(limit)
                rows = conn.execute(sql, params).fetchall()
                if rows or mode == "ids":
                    return {
                        "query": q,
                        "mode": "ids",
                        "items": [self._row_to_dict(r) for r in rows],
                    }
                # Auto fallback to Chinese definition search when multi-char CJK query isn't an IDS combo
                if has_zh:
                    zclauses = ["zh_explanation LIKE ?"]
                    zparams: list[Any] = [f"%{q}%"]
                    if strokes is not None:
                        zclauses.append("total_strokes = ?")
                        zparams.append(strokes)
                    zsql = (
                        "SELECT * FROM characters WHERE "
                        + " AND ".join(zclauses)
                        + " ORDER BY frequency ASC, total_strokes ASC, codepoint ASC LIMIT ?"
                    )
                    zparams.append(limit)
                    zrows = conn.execute(zsql, zparams).fetchall()
                    return {
                        "query": q,
                        "mode": "zh_definition",
                        "items": [self._row_to_dict(r) for r in zrows],
                    }
                return {"query": q, "mode": "ids", "items": []}

            # 5. Pinyin search (ASCII letters)
            if mode == "pinyin" or (mode == "auto" and re.fullmatch(r"[A-Za-züÜvV0-5\s]+", q)):
                token = _normalize_ascii_pinyin(re.sub(r"[0-5]", "", q))
                clauses = ["(' ' || pinyin_ascii || ' ') LIKE ?"]
                params = [f"% {token} %"]
                if strokes is not None:
                    clauses.append("total_strokes = ?")
                    params.append(strokes)
                sql = (
                    "SELECT * FROM characters WHERE "
                    + " AND ".join(clauses)
                    + " ORDER BY frequency ASC, total_strokes ASC, codepoint ASC LIMIT ?"
                )
                params.append(limit)
                rows = conn.execute(sql, params).fetchall()
                if not rows:
                    params[0] = f"% {token}%"
                    rows = conn.execute(sql, params).fetchall()
                return {
                    "query": q,
                    "mode": "pinyin",
                    "items": [self._row_to_dict(r) for r in rows],
                }

            # 6. Stroke count only or definition fallback
            clauses = []
            params = []
            if q:
                if has_zh:
                    clauses.append("(zh_explanation LIKE ? OR definition LIKE ?)")
                    params.extend([f"%{q}%", f"%{q}%"])
                else:
                    clauses.append("definition LIKE ?")
                    params.append(f"%{q}%")
            if strokes is not None:
                clauses.append("total_strokes = ?")
                params.append(strokes)
            sql = (
                "SELECT * FROM characters WHERE "
                + " AND ".join(clauses)
                + " ORDER BY frequency ASC, total_strokes ASC, codepoint ASC LIMIT ?"
            )
            params.append(limit)
            rows = conn.execute(sql, params).fetchall()
            return {
                "query": q,
                "mode": "definition",
                "items": [self._row_to_dict(r) for r in rows],
            }

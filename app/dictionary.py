"""Offline SQLite dictionary service covering ~103k CJK characters (Unihan + IDS)."""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from pathlib import Path
from typing import Any

HEX_QUERY_RE = re.compile(r"^(?:U\+|0x)?([0-9A-Fa-f]{4,6})$")
IDC_SET = set("⿰⿱⿲⿳⿴⿵⿶⿷⿸⿹⿺⿼⿽⿾⿿㇯")


def _normalize_ascii_pinyin(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text)
    cleaned = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return cleaned.replace("ü", "v").replace("Ü", "v").lower().strip()


class DictionaryService:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    @property
    def available(self) -> bool:
        return self.db_path.is_file() and self.db_path.stat().st_size > 0

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        ids_raw = row["ids"] or ""
        ids_list = [s.strip() for s in ids_raw.split("|") if s.strip()]
        comp_chars = list(row["ids_components"] or "")
        return {
            "char": row["char"],
            "codepoint": row["codepoint"],
            "hex": row["hex"],
            "block": row["block"],
            "pinyin": row["pinyin"] or "",
            "cantonese": row["cantonese"] or "",
            "definition": row["definition"] or "",
            "radical_num": row["radical_num"],
            "radical_char": row["radical_char"] or "",
            "additional_strokes": row["additional_strokes"],
            "total_strokes": row["total_strokes"],
            "ids": ids_list,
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
            return {"available": False, "total": 0, "blocks": []}
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM characters").fetchone()[0]
            blocks = [
                {"block": r["block"], "count": r["cnt"]}
                for r in conn.execute(
                    "SELECT block, COUNT(*) AS cnt FROM characters GROUP BY block ORDER BY cnt DESC"
                ).fetchall()
            ]
        return {"available": True, "total": total, "blocks": blocks}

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
            "radical_num": None,
            "radical_char": "",
            "additional_strokes": None,
            "total_strokes": None,
            "ids": [],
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
        """Search by character, Unicode hex, pinyin, IDS components, or English meaning."""
        if not self.available:
            return {"query": query, "mode": mode, "items": []}

        q = query.strip()
        if not q and strokes is None:
            return {"query": query, "mode": mode, "items": []}

        limit = max(1, min(limit, 100))
        with self._connect() as conn:
            # 1. Exact single character
            if mode == "auto" and len(q) == 1 and ord(q) >= 0x2E80:
                row = conn.execute("SELECT * FROM characters WHERE char = ?", (q,)).fetchone()
                items = [self._row_to_dict(row)] if row else []
                # Also show characters containing this character as an IDS component
                comp_rows = conn.execute(
                    """
                    SELECT * FROM characters
                    WHERE ids_components LIKE ? AND char != ?
                    ORDER BY frequency ASC, total_strokes ASC, codepoint ASC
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

            # 3. IDS component search (multiple CJK components or explicit ids mode)
            non_idc_cjk = [c for c in q if ord(c) >= 0x2E80 and c not in IDC_SET]
            if mode == "ids" or (mode == "auto" and non_idc_cjk):
                clauses = []
                params: list[Any] = []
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
                return {
                    "query": q,
                    "mode": "ids",
                    "items": [self._row_to_dict(r) for r in rows],
                }

            # 4. Pinyin search (ASCII letters)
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
                    # Prefix fallback
                    params[0] = f"% {token}%"
                    rows = conn.execute(sql, params).fetchall()
                return {
                    "query": q,
                    "mode": "pinyin",
                    "items": [self._row_to_dict(r) for r in rows],
                }

            # 5. Stroke count only or definition fallback
            clauses = []
            params = []
            if q:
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

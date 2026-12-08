"""Gemini multimodal Chinese character recognition engine with retry and image preprocessing."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import re
from typing import Any

import httpx
from PIL import Image, ImageEnhance, ImageOps

MODE_INSTRUCTIONS: dict[str, str] = {
    "general": (
        "这是一张包含汉字的截图、拍照或手写图片。请精准识别图片中的目标汉字（如果是单个特写字，给出 Top-1 至 Top-5 候选；如果是多字词句，在 full_text 中输出完整文本，同时把其中最值得查证或最关键的汉字列在 candidates 中）。"
    ),
    "rare": (
        "图片中很可能是生僻字、姓氏/地名罕见字或 Unicode CJK 扩展区汉字（Ext A–I）。请特别仔细观察每一处偏旁部首和笔画，切忌因为生僻就强行替换成常见形近字！请同时给出你看到的偏旁拆字线索（ids_hint，如 '⿰金龙'）。"
    ),
    "ancient": (
        "图片来自古籍雕版、碑帖、石刻、印章或繁体异体文献。请优先忠实还原原字形（保留原繁体/异体字），不要擅自简化；如图片为竖排古籍/碑刻，务必严格按「从右至左、由上至下」的正确阅读顺序拼接 full_text，并在 classical 字段给出标点句读、白话译文与疑难简注。"
    ),
    "classical_vertical": (
        "图片是竖排古籍、线装书、碑刻拓片或文言题跋。请严格按传统「从右至左、每列由上至下」顺序逐字忠实还原原文（保留原繁体/异体字）到 full_text，并务必完整填写 classical 字段：包含 original_text（按阅读顺序还原的原文）、punctuated_text（加现代规范标点的句读版）、vernacular_zh（准确通畅的现代白话译文）、reading_order（如「从右至左竖排」或「从左至右横排」）、notes（2~5条通假字/典故/疑难字词简注）。"
    ),
    "calligraphy": (
        "图片是书法作品（楷、行、草、隶、篆书）或连笔手写字。请结合书法笔势、草法规则与上下文语境推理识别，若为竖排条幅/手卷请按从右至左顺序还原 full_text，给出最可能的 Top-5 候选字，并在 reason 中简述笔法判断依据。"
    ),
}

SYSTEM_PROMPT = """你是一位精通文字学、古籍版本、书法碑帖与 Unicode CJK 全字符集的汉字识别专家。
请严格只输出一个合法 JSON 对象，不要包含 Markdown 代码块或任何多余说明，结构如下：
{
  "full_text": "图片中识别到的完整文本（单字则为一个汉字；竖排古籍按从右至左顺序还原）",
  "is_single_char": true,
  "ids_hint": "若为单字或生僻字，给出偏旁结构拆字线索（如 ⿰日月），多字可留空",
  "summary": "一句话简述字体风格、字形特征或识别要点（中文）",
  "candidates": [
    {
      "char": "单个汉字",
      "confidence": 0.95,
      "reason": "简短说明为什么是这个字（部首/笔势/语境）"
    }
  ],
  "classical": {
    "is_vertical": false,
    "reading_order": "",
    "original_text": "",
    "punctuated_text": "",
    "vernacular_zh": "",
    "notes": []
  }
}
要求：
1. candidates 按置信度从高到低排列，最多 5 个，每个 char 必须是单个汉字。
2. 遇到生僻字、古字或异体字，务必忠实输出准确 Unicode 汉字，不要随意替换成常用字。
3. confidence 为 0 到 1 之间的浮点数。
4. 若图片是文言古籍、碑帖、对联或用户选择了古籍/竖排模式，务必在 classical 中给出句读标点与白话翻译；普通现代单字截图可将 classical 留空字段。"""

CLASSICAL_TEXT_PROMPT = """你是一位精通古汉语、古籍校勘与文献句读的学者。
请对用户提供的古文/碑文/诗词/繁体文本进行精确断句标点、白话翻译和疑难简注。
严格只输出一个合法 JSON 对象，不要包含 Markdown 代码块：
{
  "is_vertical": true,
  "reading_order": "传统竖排对照",
  "original_text": "清理多余空格后的原始文本（保留原繁简字形）",
  "punctuated_text": "添加准确现代标点符号后的句读版",
  "vernacular_zh": "准确、晓畅、忠于原意的现代白话译文",
  "notes": ["通假字、生僻字或典故简注（简明扼要，2-5条）"]
}"""

JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def preprocess_image(
    image_bytes: bytes,
    invert: bool = False,
    enhance_contrast: bool = False,
    max_side: int = 1280,
) -> tuple[bytes, str]:
    """Normalize image orientation, size, and optional ancient-rubbing/contrast enhancement."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            rgba = img.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[-1])
            img = bg
        else:
            img = img.convert("RGB")

        if invert:
            img = ImageOps.invert(img)
        if enhance_contrast:
            img = ImageOps.autocontrast(img, cutoff=2)
            img = ImageEnhance.Contrast(img).enhance(1.45)
            img = ImageEnhance.Sharpness(img).enhance(1.3)

        if max(img.size) > max_side:
            img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        return buf.getvalue(), "image/png"


def _extract_json(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = JSON_BLOCK_RE.search(text)
        if match:
            return json.loads(match.group(0))
        raise ValueError(f"Gemini returned non-JSON response: {raw_text[:200]}")


async def recognize_with_gemini(
    image_bytes: bytes,
    *,
    api_key: str,
    model: str,
    api_base: str,
    mode: str = "general",
    user_hint: str = "",
    invert: bool = False,
    enhance_contrast: bool = False,
    max_retries: int = 2,
) -> dict[str, Any]:
    if not api_key:
        raise RuntimeError(
            "未配置 GEMINI_API_KEY。请切换到「纯离线本地」模式，或配置 GEMINI_API_KEY 后重试。"
        )

    processed_bytes, mime_type = preprocess_image(
        image_bytes,
        invert=invert,
        enhance_contrast=enhance_contrast,
    )
    b64_image = base64.b64encode(processed_bytes).decode("ascii")

    prompt_parts = [MODE_INSTRUCTIONS.get(mode, MODE_INSTRUCTIONS["general"])]
    if user_hint.strip():
        prompt_parts.append(f"用户补充线索：{user_hint.strip()}")
    user_prompt = "\n".join(prompt_parts)

    url = f"{api_base}/models/{model}:generateContent"
    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": user_prompt},
                    {"inline_data": {"mime_type": mime_type, "data": b64_image}},
                ],
            }
        ],
        "generationConfig": {
            "temperature": 0.15,
            "responseMimeType": "application/json",
        },
    }

    last_err: str = ""
    body: dict[str, Any] | None = None
    async with httpx.AsyncClient(timeout=60.0, trust_env=True) as client:
        for attempt in range(max_retries + 1):
            try:
                resp = await client.post(url, params={"key": api_key}, json=payload)
            except httpx.HTTPError as exc:
                last_err = f"网络请求异常：{exc}"
                if attempt < max_retries:
                    await asyncio.sleep(1.2 * (attempt + 1))
                    continue
                raise RuntimeError(last_err) from exc

            if resp.status_code < 400:
                body = resp.json()
                break

            last_err = f"Gemini API 请求失败 ({resp.status_code}): {resp.text[:400]}"
            if resp.status_code in RETRYABLE_STATUS_CODES and attempt < max_retries:
                await asyncio.sleep(1.2 * (attempt + 1))
                continue
            raise RuntimeError(last_err)

    if body is None:
        raise RuntimeError(last_err or "Gemini API 请求失败")

    candidates = body.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"Gemini 未返回候选结果：{json.dumps(body, ensure_ascii=False)[:300]}")

    parts = candidates[0].get("content", {}).get("parts", [])
    text_out = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
    parsed = _extract_json(text_out)

    raw_cands = parsed.get("candidates") or []
    norm_cands: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw_cands:
        if not isinstance(item, dict):
            continue
        ch = str(item.get("char", "")).strip()
        if not ch:
            continue
        ch = ch[0]
        if ch in seen:
            continue
        seen.add(ch)
        try:
            conf = float(item.get("confidence", 0.5))
        except (TypeError, ValueError):
            conf = 0.5
        norm_cands.append(
            {
                "char": ch,
                "confidence": max(0.0, min(1.0, conf)),
                "reason": str(item.get("reason", "")).strip(),
            }
        )

    full_text = str(parsed.get("full_text", "")).strip()
    if not norm_cands and full_text:
        for ch in full_text:
            if ord(ch) >= 0x2E80 and ch not in seen:
                seen.add(ch)
                norm_cands.append({"char": ch, "confidence": 0.8, "reason": "提取自完整识别文本"})
                if len(norm_cands) >= 5:
                    break

    return {
        "full_text": full_text,
        "is_single_char": bool(parsed.get("is_single_char", len(full_text) <= 1)),
        "ids_hint": str(parsed.get("ids_hint", "")).strip(),
        "summary": str(parsed.get("summary", "")).strip(),
        "model": model,
        "mode": mode,
        "candidates": norm_cands[:5],
        "classical": _normalize_classical(parsed.get("classical"), fallback_text=full_text),
    }


def _normalize_classical(raw: Any, fallback_text: str = "") -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    punct = str(raw.get("punctuated_text", "")).strip()
    vern = str(raw.get("vernacular_zh", "")).strip()
    orig = str(raw.get("original_text", "")).strip() or fallback_text.strip()
    notes_raw = raw.get("notes") or []
    notes = [str(n).strip() for n in notes_raw if str(n).strip()][:6] if isinstance(notes_raw, list) else []
    if not (punct or vern or notes):
        return None
    return {
        "is_vertical": bool(raw.get("is_vertical", False)),
        "reading_order": str(raw.get("reading_order", "")).strip(),
        "original_text": orig,
        "punctuated_text": punct,
        "vernacular_zh": vern,
        "notes": notes,
    }


async def _call_gemini_json(
    *,
    api_key: str,
    model: str,
    api_base: str,
    payload: dict[str, Any],
    max_retries: int = 2,
) -> dict[str, Any]:
    if not api_key:
        raise RuntimeError(
            "未配置 GEMINI_API_KEY。请切换到「纯离线本地」模式，或配置 GEMINI_API_KEY 后重试。"
        )
    url = f"{api_base}/models/{model}:generateContent"
    last_err = ""
    body: dict[str, Any] | None = None
    async with httpx.AsyncClient(timeout=60.0, trust_env=True) as client:
        for attempt in range(max_retries + 1):
            try:
                resp = await client.post(url, params={"key": api_key}, json=payload)
            except httpx.HTTPError as exc:
                last_err = f"网络请求异常：{exc}"
                if attempt < max_retries:
                    await asyncio.sleep(1.2 * (attempt + 1))
                    continue
                raise RuntimeError(last_err) from exc

            if resp.status_code < 400:
                body = resp.json()
                break

            last_err = f"Gemini API 请求失败 ({resp.status_code}): {resp.text[:400]}"
            if resp.status_code in RETRYABLE_STATUS_CODES and attempt < max_retries:
                await asyncio.sleep(1.2 * (attempt + 1))
                continue
            raise RuntimeError(last_err)

    if body is None:
        raise RuntimeError(last_err or "Gemini API 请求失败")

    candidates = body.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"Gemini 未返回候选结果：{json.dumps(body, ensure_ascii=False)[:300]}")

    parts = candidates[0].get("content", {}).get("parts", [])
    text_out = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
    return _extract_json(text_out)


async def analyze_classical_text(
    text: str,
    *,
    api_key: str,
    model: str,
    api_base: str,
    max_retries: int = 2,
) -> dict[str, Any]:
    """Add modern punctuation (句读), vernacular Chinese translation, and philological notes."""
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("待分析文本为空")
    payload = {
        "system_instruction": {"parts": [{"text": CLASSICAL_TEXT_PROMPT}]},
        "contents": [
            {
                "role": "user",
                "parts": [{"text": f"请为以下古文/碑文/诗词做句读标点、白话直译与疑难简注：\n\n{cleaned}"}],
            }
        ],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
        },
    }
    parsed = await _call_gemini_json(
        api_key=api_key,
        model=model,
        api_base=api_base,
        payload=payload,
        max_retries=max_retries,
    )
    classical = _normalize_classical(parsed, fallback_text=cleaned) or {
        "is_vertical": True,
        "reading_order": "传统竖排对照",
        "original_text": cleaned,
        "punctuated_text": cleaned,
        "vernacular_zh": "",
        "notes": [],
    }
    return {"classical": classical, "model": model}


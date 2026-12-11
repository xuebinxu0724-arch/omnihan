"""FastAPI application for OmniHan (万字识) — Phase 2 Dual-Engine + 100k Glyph Search + Page Detection."""

from __future__ import annotations

import asyncio
from collections import defaultdict, deque
import hashlib
import hmac
import threading
import time
from typing import Any

import uvicorn
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response as FastAPIResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.calligraphy import CalligraphyService
from app.config import get_settings
from app.daily import build_daily_payload, render_evolution_strip_png
from app.dictionary import DictionaryService
from app.engines.glyph_search import GlyphSearchEngine
from app.engines.local_ocr import LocalOCREngine
from app.engines.vlm_gemini import analyze_classical_text, recognize_with_gemini

AUTH_COOKIE_NAME = "omnihan_auth"

FONT_MANIFEST: list[dict[str, str]] = [
    {
        "family": "OmniNotoSans",
        "path": "noto-sans-sc/NotoSansSC-Regular.otf",
        "weight": "400",
        "style": "sans",
        "label": "思源黑体 SC",
    },
    {
        "family": "OmniNotoSans",
        "path": "noto-sans-sc/NotoSansSC-Bold.otf",
        "weight": "700",
        "style": "sans",
        "label": "思源黑体 SC Bold",
    },
    {
        "family": "OmniNotoSerif",
        "path": "noto-serif-sc/NotoSerifSC-Regular.otf",
        "weight": "400",
        "style": "serif",
        "label": "思源宋体 SC",
    },
    {
        "family": "OmniWenKai",
        "path": "lxgw-wenkai/LXGWWenKai-Regular.ttf",
        "weight": "400",
        "style": "kai",
        "label": "霞鹜文楷",
    },
    {
        "family": "OmniPlangothicP1",
        "path": "plangothic/PlangothicP1-Regular.ttf",
        "weight": "400",
        "style": "fallback-sans",
        "label": "遍黑体 P1 (CJK Ext A-I)",
    },
    {
        "family": "OmniPlangothicP2",
        "path": "plangothic/PlangothicP2-Regular.ttf",
        "weight": "400",
        "style": "fallback-sans",
        "label": "遍黑体 P2 (CJK Ext A-I)",
    },
    {
        "family": "OmniJigmo",
        "path": "jigmo/Jigmo.ttf",
        "weight": "400",
        "style": "fallback-serif",
        "label": "字雲 Jigmo (BMP)",
    },
    {
        "family": "OmniJigmo2",
        "path": "jigmo/Jigmo2.ttf",
        "weight": "400",
        "style": "fallback-serif",
        "label": "字雲 Jigmo2 (Ext B-F)",
    },
    {
        "family": "OmniJigmo3",
        "path": "jigmo/Jigmo3.ttf",
        "weight": "400",
        "style": "fallback-serif",
        "label": "字雲 Jigmo3 (Ext G-I)",
    },
    {
        "family": "OmniCalligOracle",
        "path": "calligraphy/Oracular-Regular.ttf",
        "weight": "400",
        "style": "calligraphy",
        "label": "镜原甲骨 Oracular (SIL OFL)",
    },
    {
        "family": "OmniCalligBronze",
        "path": "calligraphy/JFZSKSealScript.ttf",
        "weight": "400",
        "style": "calligraphy",
        "label": "敬峰中山王篆 金文 (SIL OFL)",
    },
    {
        "family": "OmniCalligSeal",
        "path": "calligraphy/ShuowenSeal.ttf",
        "weight": "400",
        "style": "calligraphy",
        "label": "说文小篆 (开元/全字库)",
    },
    {
        "family": "OmniCalligClerical",
        "path": "calligraphy/UnYetgul.ttf",
        "weight": "400",
        "style": "calligraphy",
        "label": "古隶 UnYetgul",
    },
    {
        "family": "OmniCalligRegular",
        "path": "calligraphy/MaShanZheng-Regular.ttf",
        "weight": "400",
        "style": "calligraphy",
        "label": "钟齐马善政毛笔楷书",
    },
    {
        "family": "OmniCalligRunning",
        "path": "calligraphy/ZhiMangXing-Regular.ttf",
        "weight": "400",
        "style": "calligraphy",
        "label": "钟齐志莽行书",
    },
    {
        "family": "OmniCalligCursive",
        "path": "calligraphy/LiuJianMaoCao-Regular.ttf",
        "weight": "400",
        "style": "calligraphy",
        "label": "钟齐流江毛草",
    },
]


class CachedStaticFiles(StaticFiles):
    """StaticFiles with long-lived immutable browser caching for font binaries."""

    async def get_response(self, path: str, scope: Any) -> Response:
        resp = await super().get_response(path, scope)
        if resp.status_code == 200:
            resp.headers["Cache-Control"] = "public, max-age=2592000, immutable"
        return resp


class LoginPayload(BaseModel):
    code: str


class ClassicalTextPayload(BaseModel):
    text: str
    engine: str = "hybrid"


def _sign_token(access_code: str) -> str:
    return hmac.new(
        access_code.encode("utf-8"),
        b"omnihan-session-v1",
        hashlib.sha256,
    ).hexdigest()


def _is_authenticated(request: Request, access_code: str) -> bool:
    if not access_code:
        return True
    expected = _sign_token(access_code)
    cookie_val = request.cookies.get(AUTH_COOKIE_NAME, "")
    if cookie_val and hmac.compare_digest(cookie_val, expected):
        return True
    header_code = request.headers.get("X-Access-Code", "").strip()
    if header_code and hmac.compare_digest(header_code, access_code):
        return True
    return False


def _client_ip(request: Request) -> str:
    xff = request.headers.get("X-Forwarded-For", "").strip()
    if xff:
        return xff.split(",")[0].strip()
    xri = request.headers.get("X-Real-IP", "").strip()
    if xri:
        return xri
    return request.client.host if request.client else "unknown"


class AIRateLimiter:
    """In-memory per-IP sliding-window limiter for external AI API calls."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check_and_record(self, key: str, per_min: int, per_day: int) -> None:
        if per_min <= 0 and per_day <= 0:
            return
        now = time.monotonic()
        day_cutoff = now - 86400.0
        min_cutoff = now - 60.0
        with self._lock:
            q = self._hits[key]
            while q and q[0] < day_cutoff:
                q.popleft()
            if per_day > 0 and len(q) >= per_day:
                raise HTTPException(
                    status_code=429,
                    detail=f"今日 AI 识字次数已达上限（{per_day} 次/天），请明天再试，或先切换「纯离线本地」引擎（不限次数）。",
                )
            if per_min > 0:
                recent = sum(1 for ts in q if ts >= min_cutoff)
                if recent >= per_min:
                    raise HTTPException(
                        status_code=429,
                        detail=f"识别频率过快（上限 {per_min} 次/分钟），请稍候几秒再试，或先切换「纯离线本地」引擎。",
                    )
            q.append(now)
            # Prune stale keys periodically if dict grows large
            if len(self._hits) > 2000:
                stale = [k for k, dq in self._hits.items() if not dq or dq[-1] < day_cutoff]
                for k in stale:
                    del self._hits[k]


def create_app() -> FastAPI:
    settings = get_settings()
    dict_svc = DictionaryService(settings.db_path)
    glyph_engine = GlyphSearchEngine(settings.glyph_index_path)
    ocr_engine = LocalOCREngine()
    callig_svc = CalligraphyService(settings.fonts_dir)
    ai_limiter = AIRateLimiter()

    app = FastAPI(
        title="万字识 OmniHan",
        description="全能汉字识别与查字系统（10 万字开源全字库 + 汉字七体演变 + 笔顺动画 + 古籍竖排句读译文 + 10 万字形向量检索 + RapidOCR + Gemini）",
        version="0.5.0",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def require_auth(request: Request) -> None:
        cur = get_settings()
        if not _is_authenticated(request, cur.access_code):
            raise HTTPException(status_code=401, detail="需要访问口令才能使用万字识")

    def enforce_ai_rate_limit(request: Request) -> None:
        cur = get_settings()
        ai_limiter.check_and_record(
            _client_ip(request),
            per_min=cur.rate_limit_per_min,
            per_day=cur.rate_limit_per_day,
        )

    def available_fonts() -> list[dict[str, Any]]:
        cur = get_settings()
        result = []
        for spec in FONT_MANIFEST:
            file_path = cur.fonts_dir / spec["path"]
            result.append(
                {
                    **spec,
                    "available": file_path.is_file(),
                    "url": f"/fonts/{spec['path']}",
                }
            )
        return result

    def attach_calligraphy(info: dict[str, Any] | None) -> dict[str, Any] | None:
        if info is None:
            return None
        info["calligraphy"] = callig_svc.resolve_for_char(info)
        variants = list(info.get("simplified") or []) + list(info.get("traditional") or [])
        info["has_strokes"] = dict_svc.has_strokes(info["char"], variants=variants)
        return info

    def enrich_glyph_matches(matches: list[dict[str, Any]]) -> list[dict[str, Any]]:
        chars = [m["char"] for m in matches]
        dmap = dict_svc.lookup_many(chars)
        for m in matches:
            info = dmap.get(m["char"])
            if info:
                attach_calligraphy(info)
                m["pinyin"] = info.get("pinyin", "")
                m["block"] = info.get("block", "")
                m["dict"] = info
        return matches

    @app.get("/api/health")
    async def health(request: Request) -> dict[str, Any]:
        cur = get_settings()
        authed = _is_authenticated(request, cur.access_code)
        fonts = available_fonts()
        return {
            "status": "ok",
            "version": "0.5.0",
            "auth_required": bool(cur.access_code),
            "authenticated": authed,
            "cloud_run": cur.is_cloud_run,
            "gemini_configured": bool(cur.gemini_api_key),
            "gemini_model": cur.gemini_model,
            "gemini_pro_model": cur.gemini_pro_model,
            "local_ocr_available": ocr_engine.available,
            "glyph_index": glyph_engine.stats() if authed else {"available": glyph_engine.available, "unique_chars": 0},
            "calligraphy": callig_svc.stats() if authed else {"ready": 0, "total": 7},
            "dictionary": dict_svc.stats() if authed else {"available": dict_svc.available, "total": 0},
            "fonts_available": sum(1 for f in fonts if f["available"]),
            "fonts_total": len(fonts),
        }

    @app.post("/api/auth/login")
    async def auth_login(payload: LoginPayload, request: Request, response: Response) -> dict[str, Any]:
        cur = get_settings()
        if not cur.access_code:
            return {"ok": True, "auth_required": False}
        if not hmac.compare_digest(payload.code.strip(), cur.access_code):
            raise HTTPException(status_code=401, detail="访问口令错误")
        is_https = (
            request.url.scheme == "https"
            or request.headers.get("x-forwarded-proto", "").lower() == "https"
        )
        response.set_cookie(
            key=AUTH_COOKIE_NAME,
            value=_sign_token(cur.access_code),
            max_age=60 * 60 * 24 * 30,
            httponly=True,
            samesite="lax",
            secure=is_https,
        )
        return {"ok": True, "auth_required": True}

    @app.post("/api/auth/logout")
    async def auth_logout(response: Response) -> dict[str, Any]:
        response.delete_cookie(key=AUTH_COOKIE_NAME)
        return {"ok": True}

    @app.get("/api/fonts")
    async def list_fonts() -> dict[str, Any]:
        return {"fonts": available_fonts()}

    def _stroke_fallbacks(info: dict[str, Any] | None) -> list[tuple[str, str]]:
        if not info:
            return []
        fb: list[tuple[str, str]] = []
        fb.extend((c, "简") for c in (info.get("simplified") or []))
        fb.extend((c, "繁") for c in (info.get("traditional") or []))
        return fb

    @app.get("/api/char/{char}", dependencies=[Depends(require_auth)])
    async def get_char(char: str) -> dict[str, Any]:
        info = attach_calligraphy(dict_svc.lookup_char(char))
        if not info:
            raise HTTPException(status_code=404, detail="字典库未就绪或字符不存在")
        stroke_data = dict_svc.lookup_strokes(info["char"], fallback_chars=_stroke_fallbacks(info))
        info["has_strokes"] = stroke_data is not None
        related = dict_svc.search(char[0], mode="ids", limit=13)["items"]
        related = [r for r in related if r["char"] != char[0]][:12]
        return {"item": info, "containing": related}

    @app.get("/api/strokes/{char}", dependencies=[Depends(require_auth)])
    async def get_strokes(char: str) -> dict[str, Any]:
        info = dict_svc.lookup_char(char)
        stroke_data = dict_svc.lookup_strokes(char[0], fallback_chars=_stroke_fallbacks(info))
        if not stroke_data:
            raise HTTPException(status_code=404, detail="该字暂未收录标准笔顺矢量数据")
        return stroke_data

    @app.post("/api/classical-analyze", dependencies=[Depends(require_auth)])
    async def classical_analyze(request: Request, payload: ClassicalTextPayload) -> JSONResponse:
        enforce_ai_rate_limit(request)
        cur_settings = get_settings()
        selected_model = cur_settings.gemini_pro_model if payload.engine == "pro" else cur_settings.gemini_model
        try:
            res = await analyze_classical_text(
                payload.text,
                api_key=cur_settings.gemini_api_key,
                model=selected_model,
                api_base=cur_settings.gemini_api_base,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"古文句读翻译失败：{exc}") from exc
        return JSONResponse(res)

    @app.get("/api/daily", dependencies=[Depends(require_auth)])
    async def daily_char(
        date: str = Query("", description="可选日期 YYYY-MM-DD，默认北京时间今天"),
        char: str = Query("", description="可选指定汉字"),
        offset: int = Query(0, ge=-365, le=365, description="每日一字轮播偏移量"),
    ) -> dict[str, Any]:
        return build_daily_payload(
            dict_svc,
            callig_svc,
            date_str=date,
            char_override=char,
            offset=offset,
        )

    @app.get("/api/daily/strip.png", dependencies=[Depends(require_auth)])
    async def daily_strip_png(
        date: str = Query(""),
        char: str = Query(""),
        offset: int = Query(0, ge=-365, le=365),
        theme: str = Query("dark", pattern="^(dark|light)$"),
    ) -> FastAPIResponse:
        cur_settings = get_settings()
        payload = build_daily_payload(
            dict_svc,
            callig_svc,
            date_str=date,
            char_override=char,
            offset=offset,
        )
        png_bytes = await asyncio.to_thread(
            render_evolution_strip_png,
            cur_settings.fonts_dir,
            payload["scripts"],
            theme=theme,
        )
        return FastAPIResponse(
            content=png_bytes,
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=3600"},
        )

    @app.get("/api/search", dependencies=[Depends(require_auth)])
    async def search_chars(
        q: str = Query("", description="汉字、Unicode码位、拼音、IDS部件或中英文释义"),
        mode: str = Query("auto", pattern="^(auto|ids|pinyin|unicode|definition)$"),
        strokes: int | None = Query(None, ge=1, le=84),
        limit: int = Query(40, ge=1, le=100),
    ) -> dict[str, Any]:
        return dict_svc.search(q, mode=mode, strokes=strokes, limit=limit)

    @app.post("/api/detect", dependencies=[Depends(require_auth)])
    async def detect_boxes(
        image: UploadFile = File(...),
        invert: bool = Form(False),
    ) -> JSONResponse:
        img_bytes = await image.read()
        if not img_bytes:
            raise HTTPException(status_code=400, detail="上传的图片为空")
        try:
            res = await asyncio.to_thread(ocr_engine.detect_and_read, img_bytes, invert)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"文字框检测失败：{exc}") from exc
        return JSONResponse(res)

    @app.post("/api/glyph-search", dependencies=[Depends(require_auth)])
    async def glyph_search(
        image: UploadFile = File(...),
        top_k: int = Form(12),
        invert: bool = Form(False),
    ) -> JSONResponse:
        img_bytes = await image.read()
        if not img_bytes:
            raise HTTPException(status_code=400, detail="上传的图片为空")
        matches = await asyncio.to_thread(
            glyph_engine.search_bytes,
            img_bytes,
            top_k=max(1, min(top_k, 30)),
            invert=invert,
        )
        return JSONResponse({"matches": enrich_glyph_matches(matches)})

    @app.post("/api/recognize", dependencies=[Depends(require_auth)])
    async def recognize(
        request: Request,
        image: UploadFile = File(...),
        mode: str = Form("general"),
        engine: str = Form("hybrid"),
        hint: str = Form(""),
        invert: bool = Form(False),
        enhance_contrast: bool = Form(False),
    ) -> JSONResponse:
        img_bytes = await image.read()
        if not img_bytes:
            raise HTTPException(status_code=400, detail="上传的图片为空")

        cur_settings = get_settings()

        if engine != "offline":
            enforce_ai_rate_limit(request)

        # Run 100k visual glyph search in parallel (fast CPU ~10ms, zero API cost)
        glyph_task = asyncio.to_thread(
            glyph_engine.search_bytes,
            img_bytes,
            top_k=10,
            invert=invert,
        )

        # Pure offline mode: RapidOCR + 100k glyph vector search (zero external API call)
        if engine == "offline":
            ocr_task = asyncio.to_thread(ocr_engine.detect_and_read, img_bytes, invert)
            glyph_matches, ocr_res = await asyncio.gather(glyph_task, ocr_task)
            glyph_matches = enrich_glyph_matches(glyph_matches)

            full_text = ocr_res.get("full_text", "").strip()
            candidates: list[dict[str, Any]] = []
            seen: set[str] = set()

            # Prefer RapidOCR text if multi-character or high-confidence single char
            for box in ocr_res.get("boxes", []):
                for ch in box.get("text", ""):
                    if ord(ch) >= 0x2E80 and ch not in seen:
                        seen.add(ch)
                        candidates.append(
                            {
                                "char": ch,
                                "confidence": box.get("confidence", 0.8),
                                "reason": "离线 RapidOCR 识别",
                                "dict": attach_calligraphy(dict_svc.lookup_char(ch)),
                            }
                        )
                        if len(candidates) >= 5:
                            break
                if len(candidates) >= 5:
                    break

            # Fill remaining slots from 100k visual glyph search (handles rare/handwritten single chars!)
            for gm in glyph_matches:
                ch = gm["char"]
                if ch not in seen:
                    seen.add(ch)
                    candidates.append(
                        {
                            "char": ch,
                            "confidence": gm["similarity"],
                            "reason": f"10 万字形向量检索（相似度 {round(gm['similarity'] * 100)}%）",
                            "dict": gm.get("dict") or attach_calligraphy(dict_svc.lookup_char(ch)),
                        }
                    )
                if len(candidates) >= 5:
                    break

            if not full_text and candidates:
                full_text = candidates[0]["char"]

            return JSONResponse(
                {
                    "full_text": full_text,
                    "is_single_char": len(full_text) <= 1,
                    "ids_hint": "",
                    "summary": "纯离线本地识别（RapidOCR + 10 万字形视觉向量库，零 API 消耗）",
                    "model": "offline (RapidOCR + 100k Glyph)",
                    "mode": mode,
                    "engine": "offline",
                    "candidates": candidates[:5],
                    "glyph_matches": glyph_matches,
                    "ids_matches": [],
                }
            )

        # Online dual-engine mode: Gemini (flash-lite or pro) + 100k glyph search in parallel
        selected_model = cur_settings.gemini_pro_model if engine == "pro" else cur_settings.gemini_model
        vlm_coro = recognize_with_gemini(
            img_bytes,
            api_key=cur_settings.gemini_api_key,
            model=selected_model,
            api_base=cur_settings.gemini_api_base,
            mode=mode,
            user_hint=hint,
            invert=invert,
            enhance_contrast=enhance_contrast,
        )

        try:
            vlm_result, glyph_matches = await asyncio.gather(vlm_coro, glyph_task)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"识别失败：{exc}") from exc

        glyph_matches = enrich_glyph_matches(glyph_matches)

        cand_chars = [c["char"] for c in vlm_result.get("candidates", [])]
        dict_map = dict_svc.lookup_many(cand_chars)
        for cand in vlm_result.get("candidates", []):
            ch = cand["char"]
            cand["dict"] = attach_calligraphy(dict_map.get(ch) or dict_svc.lookup_char(ch))

        ids_hint = vlm_result.get("ids_hint", "")
        ids_matches: list[dict[str, Any]] = []
        if ids_hint:
            ids_matches = dict_svc.search(ids_hint, mode="ids", limit=8).get("items", [])

        return JSONResponse(
            {
                **vlm_result,
                "engine": engine,
                "glyph_matches": glyph_matches,
                "ids_matches": ids_matches,
            }
        )

    if settings.fonts_dir.is_dir():
        app.mount("/fonts", CachedStaticFiles(directory=str(settings.fonts_dir)), name="fonts")

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(settings.web_dir / "index.html")

    @app.get("/manifest.json")
    async def pwa_manifest() -> FileResponse:
        return FileResponse(
            settings.web_dir / "manifest.json",
            media_type="application/manifest+json",
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/sw.js")
    async def pwa_sw() -> FileResponse:
        return FileResponse(
            settings.web_dir / "sw.js",
            media_type="application/javascript",
            headers={
                "Cache-Control": "no-cache",
                "Service-Worker-Allowed": "/",
            },
        )

    @app.get("/apple-touch-icon.png")
    async def apple_touch_icon() -> FileResponse:
        return FileResponse(
            settings.web_dir / "icons/apple-touch-icon.png",
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=604800"},
        )

    if settings.web_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(settings.web_dir)), name="static")

    return app


app = create_app()


def run() -> None:
    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)


if __name__ == "__main__":
    run()

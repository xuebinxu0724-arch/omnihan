"""FastAPI application for OmniHan (万字识)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.dictionary import DictionaryService
from app.engines.vlm_gemini import recognize_with_gemini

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
]


def create_app() -> FastAPI:
    settings = get_settings()
    dict_svc = DictionaryService(settings.db_path)

    app = FastAPI(
        title="万字识 OmniHan",
        description="全能汉字识别与查字系统（10 万字开源全字库 + Unihan/IDS 离线字典 + Gemini 多模态识别）",
        version="0.1.0",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def available_fonts() -> list[dict[str, Any]]:
        result = []
        for spec in FONT_MANIFEST:
            file_path = settings.fonts_dir / spec["path"]
            result.append(
                {
                    **spec,
                    "available": file_path.is_file(),
                    "url": f"/fonts/{spec['path']}",
                }
            )
        return result

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        fonts = available_fonts()
        return {
            "status": "ok",
            "gemini_configured": bool(settings.gemini_api_key),
            "gemini_model": settings.gemini_model,
            "dictionary": dict_svc.stats(),
            "fonts_available": sum(1 for f in fonts if f["available"]),
            "fonts_total": len(fonts),
        }

    @app.get("/api/fonts")
    async def list_fonts() -> dict[str, Any]:
        return {"fonts": available_fonts()}

    @app.get("/api/char/{char}")
    async def get_char(char: str) -> dict[str, Any]:
        info = dict_svc.lookup_char(char)
        if not info:
            raise HTTPException(status_code=404, detail="字典库未就绪或字符不存在")
        # Also include up to 12 characters that contain this char as a component
        related = dict_svc.search(char[0], mode="ids", limit=13)["items"]
        related = [r for r in related if r["char"] != char[0]][:12]
        return {"item": info, "containing": related}

    @app.get("/api/search")
    async def search_chars(
        q: str = Query("", description="汉字、Unicode码位、拼音、IDS部件或英文释义"),
        mode: str = Query("auto", pattern="^(auto|ids|pinyin|unicode|definition)$"),
        strokes: int | None = Query(None, ge=1, le=84),
        limit: int = Query(40, ge=1, le=100),
    ) -> dict[str, Any]:
        return dict_svc.search(q, mode=mode, strokes=strokes, limit=limit)

    @app.post("/api/recognize")
    async def recognize(
        image: UploadFile = File(...),
        mode: str = Form("general"),
        hint: str = Form(""),
        invert: bool = Form(False),
        enhance_contrast: bool = Form(False),
    ) -> JSONResponse:
        img_bytes = await image.read()
        if not img_bytes:
            raise HTTPException(status_code=400, detail="上传的图片为空")

        cur_settings = get_settings()
        try:
            vlm_result = await recognize_with_gemini(
                img_bytes,
                api_key=cur_settings.gemini_api_key,
                model=cur_settings.gemini_model,
                api_base=cur_settings.gemini_api_base,
                mode=mode,
                user_hint=hint,
                invert=invert,
                enhance_contrast=enhance_contrast,
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"识别失败：{exc}") from exc

        # Enrich candidates with offline Unihan + IDS dictionary
        cand_chars = [c["char"] for c in vlm_result.get("candidates", [])]
        dict_map = dict_svc.lookup_many(cand_chars)
        for cand in vlm_result.get("candidates", []):
            ch = cand["char"]
            cand["dict"] = dict_map.get(ch) or dict_svc.lookup_char(ch)

        # If VLM provided an IDS hint, also attach local IDS matches for rare-char cross-check
        ids_hint = vlm_result.get("ids_hint", "")
        ids_matches: list[dict[str, Any]] = []
        if ids_hint:
            ids_matches = dict_svc.search(ids_hint, mode="ids", limit=8).get("items", [])

        return JSONResponse(
            {
                **vlm_result,
                "ids_matches": ids_matches,
            }
        )

    if settings.fonts_dir.is_dir():
        app.mount("/fonts", StaticFiles(directory=str(settings.fonts_dir)), name="fonts")

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(settings.web_dir / "index.html")

    if settings.web_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(settings.web_dir)), name="static")

    return app


app = create_app()


def run() -> None:
    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)


if __name__ == "__main__":
    run()

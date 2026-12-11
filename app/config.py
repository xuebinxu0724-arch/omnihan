"""Configuration and environment loader for OmniHan."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
FONTS_DIR = DATA_DIR / "fonts"
DB_PATH = DATA_DIR / "omnihan.db"
GLYPH_INDEX_PATH = DATA_DIR / "glyph_index.npz"
WEB_DIR = ROOT_DIR / "web"


def _load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def load_dotenv_files() -> None:
    for candidate in (
        ROOT_DIR / ".env",
        Path.home() / ".omnihan.env",
    ):
        _load_env_file(candidate)


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    gemini_api_key: str
    gemini_model: str
    gemini_pro_model: str
    gemini_api_base: str
    access_code: str
    db_path: Path
    glyph_index_path: Path
    fonts_dir: Path
    web_dir: Path
    is_cloud_run: bool
    rate_limit_per_min: int
    rate_limit_per_day: int


def _parse_int_env(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return max(0, int(raw))
    except ValueError:
        return default


def get_settings() -> Settings:
    load_dotenv_files()
    is_cloud_run = bool(os.environ.get("K_SERVICE") or os.environ.get("PORT"))
    default_host = "0.0.0.0" if is_cloud_run else "127.0.0.1"
    port_raw = os.environ.get("PORT") or os.environ.get("OMNIHAN_PORT") or "8790"
    return Settings(
        host=os.environ.get("OMNIHAN_HOST", default_host),
        port=int(port_raw),
        gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
        gemini_model=os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
        gemini_pro_model=os.environ.get("GEMINI_PRO_MODEL", "gemini-2.5-pro").strip(),
        gemini_api_base=os.environ.get(
            "GEMINI_API_BASE",
            "https://generativelanguage.googleapis.com/v1beta",
        ).rstrip("/"),
        access_code=os.environ.get("OMNIHAN_ACCESS_CODE", "").strip(),
        db_path=Path(os.environ.get("OMNIHAN_DB_PATH", str(DB_PATH))),
        glyph_index_path=Path(os.environ.get("OMNIHAN_GLYPH_INDEX_PATH", str(GLYPH_INDEX_PATH))),
        fonts_dir=Path(os.environ.get("OMNIHAN_FONTS_DIR", str(FONTS_DIR))),
        web_dir=WEB_DIR,
        is_cloud_run=is_cloud_run,
        rate_limit_per_min=_parse_int_env("OMNIHAN_RATE_LIMIT_PER_MIN", 12),
        rate_limit_per_day=_parse_int_env("OMNIHAN_RATE_LIMIT_PER_DAY", 200),
    )

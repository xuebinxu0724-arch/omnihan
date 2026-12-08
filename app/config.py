"""Configuration and environment loader for OmniHan."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
FONTS_DIR = DATA_DIR / "fonts"
DB_PATH = DATA_DIR / "omnihan.db"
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
    gemini_api_base: str
    db_path: Path
    fonts_dir: Path
    web_dir: Path


def get_settings() -> Settings:
    load_dotenv_files()
    return Settings(
        host=os.environ.get("OMNIHAN_HOST", "127.0.0.1"),
        port=int(os.environ.get("OMNIHAN_PORT", "8790")),
        gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
        gemini_model=os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip(),
        gemini_api_base=os.environ.get(
            "GEMINI_API_BASE",
            "https://generativelanguage.googleapis.com/v1beta",
        ).rstrip("/"),
        db_path=Path(os.environ.get("OMNIHAN_DB_PATH", str(DB_PATH))),
        fonts_dir=Path(os.environ.get("OMNIHAN_FONTS_DIR", str(FONTS_DIR))),
        web_dir=WEB_DIR,
    )

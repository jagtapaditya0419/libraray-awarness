"""Environment configuration and integration status helpers."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
SQL_DIR = BASE_DIR / "sql"
DATA_DIR = BASE_DIR / "data"
FRONTEND_DIR = BASE_DIR / "frontend"

load_dotenv(BASE_DIR / ".env")


def _normalize_supabase_url(raw: str) -> str:
    cleaned = raw.strip().rstrip("/")
    if cleaned.endswith("/rest/v1"):
        cleaned = cleaned[: -len("/rest/v1")]
    return cleaned.rstrip("/")


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "").strip()
    supabase_url: str = _normalize_supabase_url(os.getenv("SUPABASE_URL", ""))
    supabase_key: str = os.getenv("SUPABASE_KEY", "").strip()
    openalex_api_key: str = os.getenv("OPENALEX_API_KEY", "").strip()
    google_books_api_key: str = os.getenv("GOOGLE_BOOKS_API_KEY", "").strip()
    open_library_user_agent: str = os.getenv(
        "OPEN_LIBRARY_USER_AGENT",
        "VidyaSetuLibraryPortal/1.0 (library@govtschool.edu.in)",
    ).strip()
    allow_sqlite_demo_fallback: bool = (
        os.getenv("ALLOW_SQLITE_DEMO_FALLBACK", "true").strip().lower() in {"1", "true", "yes"}
    )
    librarian_pin: str = os.getenv("LIBRARIAN_PIN", "LIB2026").strip()

    @property
    def db_mode(self) -> str:
        if self.database_url:
            return "postgres"
        if self.supabase_url and self.supabase_key:
            return "supabase_rest"
        if self.allow_sqlite_demo_fallback:
            return "sqlite_demo"
        return "unconfigured"


settings = Settings()

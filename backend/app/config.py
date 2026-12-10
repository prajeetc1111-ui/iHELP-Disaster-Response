import json
import re
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(url: str) -> str:
    """Convert standard postgres:// or postgresql:// URLs (e.g. Render) to postgresql+asyncpg://."""
    u = (url or "").strip()
    if u.startswith("postgres://"):
        u = "postgresql+asyncpg://" + u[len("postgres://") :]
    elif u.startswith("postgresql://"):
        u = "postgresql+asyncpg://" + u[len("postgresql://") :]
    if "asyncpg" in u and "sslmode=" in u:
        u = re.sub(r"([?&])sslmode=", r"\1ssl=", u)
    return u


class Settings(BaseSettings):
    APP_NAME: str = "iHELP — Intelligent Holistic Emergency Logistics Platform"
    APP_VERSION: str = "2.0.0"
    # Supports PostgreSQL (postgres:// / postgresql:// / postgresql+asyncpg://)
    # Defaults to local SQLite for zero-config startup when PostgreSQL is unavailable
    DATABASE_URL: str = "sqlite+aiosqlite:///./ihelp.db"
    CORS_ORIGINS: str | list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    FRONTEND_URL: str = ""
    CORS_ORIGIN_REGEX: str = ""
    DEMO_MODE: bool = True
    LLM_PROVIDER: str = "local_nlp"  # "gemini" | "openai" | "local_nlp"
    LLM_MODEL: str = "gemini-2.0-flash"
    LLM_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    WEATHER_API_KEY: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def normalized_database_url(self) -> str:
        return normalize_database_url(self.DATABASE_URL)

    def get_cors_origins(self) -> list[str]:
        origins: list[str] = []
        raw = self.CORS_ORIGINS
        if isinstance(raw, list):
            origins.extend([str(o).strip().rstrip("/") for o in raw if str(o).strip()])
        elif isinstance(raw, str) and raw.strip():
            s = raw.strip()
            if s.startswith("["):
                try:
                    parsed = json.loads(s)
                    if isinstance(parsed, list):
                        origins.extend([str(o).strip().rstrip("/") for o in parsed if str(o).strip()])
                except Exception:
                    pass
            else:
                origins.extend([p.strip().rstrip("/") for p in s.split(",") if p.strip()])

        if self.FRONTEND_URL.strip():
            fe = self.FRONTEND_URL.strip().rstrip("/")
            if not fe.startswith("http://") and not fe.startswith("https://"):
                fe = f"https://{fe}"
            if fe not in origins:
                origins.append(fe)

        return list(dict.fromkeys(origins))


@lru_cache
def get_settings() -> Settings:
    return Settings()

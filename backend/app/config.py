from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "iHELP — Intelligent Holistic Emergency Logistics Platform"
    APP_VERSION: str = "2.0.0"
    # Supports PostgreSQL (postgresql+asyncpg://user:pass@host:5432/ihelp)
    # Defaults to local SQLite for zero-config startup when PostgreSQL is unavailable
    DATABASE_URL: str = "sqlite+aiosqlite:///./ihelp.db"
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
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


@lru_cache
def get_settings() -> Settings:
    return Settings()

import os
from functools import lru_cache
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings loaded from environment / backend/.env."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "BriefReady API"
    app_version: str = "1.0.0"
    llm_provider: str = Field(
        default="auto",
        description="Active LLM provider: 'auto' (prefers Groq if configured, else Gemini), 'groq', or 'gemini'.",
    )
    groq_api_key: str = Field(default="", description="Backend-only Groq API key")
    groq_model: str = Field(default="openai/gpt-oss-120b")
    groq_timeout_seconds: float = Field(default=30.0, ge=1.0, le=120.0)
    groq_max_retries: int = Field(default=2, ge=0, le=5)
    gemini_api_key: str = Field(default="", description="Backend-only Google Gemini API key")
    gemini_model: str = Field(default="gemini-2.5-flash")
    gemini_timeout_seconds: float = Field(default=25.0, ge=1.0, le=120.0)
    gemini_max_retries: int = Field(default=2, ge=0, le=5)
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")
    rate_limit_requests: int = Field(default=60, ge=1)
    rate_limit_window_seconds: int = Field(default=60, ge=1)
    log_level: str = Field(default="INFO")
    max_input_chars: int = Field(default=30000, ge=500)
    max_request_body_bytes: int = Field(
        default=1_000_000,
        ge=1,
        description="Maximum accepted HTTP request body size in bytes.",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        for env_key in ("VERCEL_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
            host = os.getenv(env_key, "").strip()
            if host:
                origin = host if host.startswith("https://") else f"https://{host}"
                if origin not in origins:
                    origins.append(origin)
        return origins

    @property
    def groq_configured(self) -> bool:
        return bool(self.groq_api_key and self.groq_api_key.strip())

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_api_key.strip())

    @property
    def active_llm_provider(self) -> str:
        mode = self.llm_provider.strip().lower()
        if mode == "groq":
            return "groq"
        if mode == "gemini":
            return "gemini"
        return "groq" if self.groq_configured else "gemini"

    @property
    def active_llm_configured(self) -> bool:
        return self.groq_configured if self.active_llm_provider == "groq" else self.gemini_configured

    @property
    def active_llm_model(self) -> str:
        return self.groq_model if self.active_llm_provider == "groq" else self.gemini_model


@lru_cache
def get_settings() -> Settings:
    return Settings()

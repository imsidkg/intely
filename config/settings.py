"""Application settings with tenant-aware configuration."""

from __future__ import annotations

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="INTELY_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── LLM ──────────────────────────────────────────────────────────────
    llm_primary_provider: str = "anthropic"
    llm_primary_model: str = "claude-sonnet-4-20250514"
    llm_fallback_provider: str = "openai"
    llm_fallback_model: str = "gpt-4o"

    anthropic_api_key: SecretStr = Field(default=SecretStr(""))
    openai_api_key: SecretStr = Field(default=SecretStr(""))

    llm_temperature: float = 0.0
    llm_max_tokens: int = 4096

    # ── Vector Store (pgvector) ──────────────────────────────────────────
    database_url: str = "postgresql+asyncpg://intely:intely@localhost:5432/intely_agent"
    embedding_model: str = "text-embedding-3-large"
    embedding_dimensions: int = 3072
    rag_chunk_size: int = 1000
    rag_chunk_overlap: int = 200
    rag_top_k: int = 8

    # ── API ──────────────────────────────────────────────────────────────
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_cors_origins: list[str] = ["http://localhost:3000"]

    # ── Security ─────────────────────────────────────────────────────────
    jwt_secret: SecretStr = Field(default=SecretStr("change-me-in-production"))
    jwt_algorithm: str = "HS256"
    encryption_key: SecretStr = Field(default=SecretStr(""))

    # ── Guardian Agent ───────────────────────────────────────────────────
    guardian_poll_interval_seconds: int = 3600  # 1 hour
    guardian_max_auto_retries: int = 3

    # ── Observability ────────────────────────────────────────────────────
    log_level: str = "INFO"
    otel_endpoint: str = "http://localhost:4317"
    audit_log_table: str = "audit_log"


settings = Settings()

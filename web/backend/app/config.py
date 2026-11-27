"""Application configuration loaded from environment variables."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings managed via pydantic-settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # Vision LLM settings
    llm_api_key: str = ""
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "google/gemini-2.5-flash"

    # Storage & Queue backends (local/inline by default for zero-infra local runs)
    storage_backend: str = "local"
    local_storage_dir: str = ".local_storage"
    queue_backend: str = "inline"

    # Optional external S3 / Redis settings (used when backends != local/inline)
    s3_endpoint_url: str = "http://localhost:9000"
    s3_bucket: str = "splitbill-receipts"
    redis_url: str = "redis://localhost:6379/0"


settings = Settings()

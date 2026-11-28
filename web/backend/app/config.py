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
    public_base_url: str = "http://localhost:8000"

    # Vision LLM settings
    llm_api_key: str = ""
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "google/gemini-2.5-flash"

    # Room storage: postgres is the primary backend; memory is for tests.
    storage_backend: str = "postgres"
    database_url: str = (
        "postgresql+psycopg://fairsplit:fairsplit@localhost:5432/fairsplit"
    )

    # Explicit local-only mode. Kept for developers and the existing test suite.
    sqlite_path: str = ".local_storage/fairsplit.db"
    sqlite_busy_timeout_ms: int = 30_000

    # Receipt files are stored on disk regardless of the room storage backend.
    receipts_dir: str = ".local_storage/receipts"


settings = Settings()

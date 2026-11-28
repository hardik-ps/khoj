from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read from environment / .env. Secrets stay server-side."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"
    database_url: str = "postgresql://khoj:khoj@localhost:5432/khoj"

    llm_provider: str = "anthropic"
    anthropic_api_key: str = ""
    embedding_provider: str = ""
    embedding_api_key: str = ""
    tile_provider: str = ""
    tile_api_key: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()

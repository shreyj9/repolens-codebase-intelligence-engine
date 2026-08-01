from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "RepoLens"
    app_env: str = "development"
    database_url: str = "sqlite:///./repolens.db"
    redis_url: str = "redis://localhost:6379/0"
    repository_storage_root: Path = Path("./data/repos")
    max_upload_mb: int = 25
    cache_ttl_seconds: int = 120

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()

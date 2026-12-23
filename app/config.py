from functools import lru_cache
from pathlib import Path

from pydantic import DirectoryPath
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings from environment variables, or from a .env file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Tenon"
    frontend_path: Path = Path(__file__).parent / "static"

    # Turns on the build check, which runs the code of projects in this folder.
    # Only for a server on your own computer. Never set it on a public one.
    local_projects: DirectoryPath | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()

"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
import secrets
from typing import List
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent


class Settings(BaseSettings):
    """Central configuration for RK Fashion World AI Business Agent."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # AI Agent (Groq)
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_vision_model: str = "meta-llama/llama-4-scout-17b-16e-instruct"

    # Database
    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'rk_fashion.db').as_posix()}"

    @field_validator("database_url")
    @classmethod
    def resolve_relative_sqlite_database(cls, value: str) -> str:
        """Resolve relative SQLite paths from the repository, not the process CWD."""
        url = make_url(value)
        if (
            not url.drivername.startswith("sqlite")
            or not url.database
            or url.database == ":memory:"
            or url.database.startswith("file:")
        ):
            return value

        database_path = Path(url.database).expanduser()
        if not database_path.is_absolute():
            database_path = PROJECT_ROOT / database_path
        return url.set(database=database_path.resolve().as_posix()).render_as_string(
            hide_password=False
        )

    # Security & JWT
    jwt_secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    auth_token_expire_minutes: int = 30

    # Owner authentication email delivery
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True
    frontend_base_url: str = "http://localhost:5173"

    @field_validator("jwt_secret_key", mode="before")
    @classmethod
    def generate_jwt_secret_when_empty(cls, value):
        return value or secrets.token_urlsafe(48)

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Demo Owner Seed
    demo_owner_email: str = "owner@rkfashionworld.com"
    demo_owner_username: str = "rkowner"
    demo_owner_password: str = "RKFashion@2026"

    # Storage paths
    uploads_dir: Path = BASE_DIR / "uploads"
    pdfs_dir: Path = BASE_DIR / "generated_pdfs"

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    (settings.uploads_dir / "products").mkdir(parents=True, exist_ok=True)
    (settings.uploads_dir / "attachments").mkdir(parents=True, exist_ok=True)
    settings.pdfs_dir.mkdir(parents=True, exist_ok=True)
    return settings

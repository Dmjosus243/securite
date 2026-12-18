from secrets import token_urlsafe
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_env: str = "dev"
    api_port: int = 8000
    frontend_origin: str = "http://localhost:5173"
    jwt_secret: str = Field(default_factory=lambda: token_urlsafe(48))
    sim_seed: int = 42
    sim_speed: float = Field(default=3600, gt=0)
    llm_provider: Literal["templates", "claude", "ollama"] = "templates"
    db_path: Path = ROOT / "data" / "kengela.db"
    demo_viewer_password: str | None = Field(default=None, repr=False)
    demo_analyst_password: str | None = Field(default=None, repr=False)
    demo_admin_password: str | None = Field(default=None, repr=False)

    @field_validator("db_path")
    @classmethod
    def resolve_db_path(cls, value: Path) -> Path:
        return value if value.is_absolute() or str(value) == ":memory:" else ROOT / value

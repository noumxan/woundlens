import os
from pathlib import Path

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# a second guard against image bombs. OpenCV reads it when it is first imported
os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", "30000000")
ROOT = Path(__file__).resolve().parents[1]
SERVERLESS = bool(os.environ.get("VERCEL"))
# serverless hosts only allow writing to /tmp, and wipe it when an instance stops
LOCAL_DB = "sqlite:////tmp/woundlens.db" if SERVERLESS else f"sqlite:///{ROOT / 'storage' / 'woundlens.db'}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WOUNDLENS_", env_file=".env", extra="ignore", populate_by_name=True)
    database_url: str = Field(
        default=LOCAL_DB, validation_alias=AliasChoices("WOUNDLENS_DATABASE_URL", "DATABASE_URL", "POSTGRES_URL")
    )
    storage_backend: str = "database" if SERVERLESS else "files"  # files | database
    storage: Path = ROOT / "storage" / "images"  # never served as static files
    secret: str = ""  # left empty, one is generated and kept in the database
    token_minutes: int = 480
    image_url_minutes: int = 10
    cors_origins: list[str] = ["http://localhost:5173"]
    max_upload_mb: int = 15
    metrics_dir: Path = ROOT.parent / "ml" / "artifacts"
    auto_migrate: bool = True
    demo_enabled: bool = True  # lets anyone open a private workspace of fictional records
    demo_hours: int = 24
    demo_per_hour: int = 200
    demo_per_visitor: int = 40  # an hour. People at one event can share an address
    demo_storage_mb: int = 30  # photos one demo workspace may keep
    storage_mb: int = 300  # photos all demo workspaces may keep together
    photos_per_visitor: int = 300  # model runs each ten minutes
    # a header the proxy in front always overwrites. Empty means use the direct connection
    ip_header: str = "x-real-ip" if SERVERLESS else ""
    max_megapixels: float = 25
    study_enabled: bool = not SERVERLESS  # the user study has no sign-in, so it is off on the public site

    @field_validator("secret")
    @classmethod
    def long_enough(cls, v: str) -> str:
        if v and len(v) < 32:
            raise ValueError("WOUNDLENS_SECRET needs 32 characters or more. Try: openssl rand -hex 32")
        return v

    @field_validator("database_url")
    @classmethod
    def use_psycopg(cls, v: str) -> str:
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v.removeprefix(prefix)
        return v


settings = Settings()

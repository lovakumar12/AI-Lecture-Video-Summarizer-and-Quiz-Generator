from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / "backend" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "AI Lecture Intelligence"
    APP_ENV: str = "development"
    DEBUG: bool = True

    SECRET_KEY: str = "dev-insecure-secret-key-change-in-production-32chars"
    ENCRYPTION_MASTER_KEY: str = "dev-insecure-encryption-master-key-change-me"

    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'storage' / 'lecture_intelligence.db').as_posix()}"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    STORAGE_DIR: str = str(BASE_DIR / "storage")
    MAX_UPLOAD_SIZE_MB: int = 500
    MAX_AUDIO_CHUNK_MB: int = 24
    DEFAULT_REQUEST_TIMEOUT_SECONDS: int = 60
    DEFAULT_FREE_ONLY_MODE: bool = True
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    @property
    def resolved_database_url(self) -> str:
        url = self.DATABASE_URL
        if url.startswith("sqlite:///") and not url.startswith("sqlite:////"):
            rel_path = url[len("sqlite:///"):]
            # Handle Windows absolute path like sqlite:///C:/... vs relative sqlite:///../storage/...
            p = Path(rel_path)
            if not p.is_absolute():
                resolved = (BASE_DIR / "backend" / p).resolve()
                resolved.parent.mkdir(parents=True, exist_ok=True)
                return f"sqlite:///{resolved.as_posix()}"
        return url

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def storage_path(self) -> Path:
        p = Path(self.STORAGE_DIR)
        if not p.is_absolute():
            p = (BASE_DIR / "backend" / p).resolve()
        return p

    def ensure_storage_dirs(self) -> None:
        for sub in ("uploads", "audio", "exports"):
            (self.storage_path / sub).mkdir(parents=True, exist_ok=True)


@lru_cache()
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_storage_dirs()
    return settings

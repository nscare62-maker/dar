"""Application configuration via Pydantic BaseSettings (Firebase Edition)."""

from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: str = "development"
    APP_NAME: str = "GRIDGUARD AI"
    API_PREFIX: str = "/api/v1"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    DATABASE_URL: str = f"sqlite+aiosqlite:///{(BACKEND_DIR / 'gridguard_local.db').as_posix()}"

    # Firebase configuration
    FIREBASE_PROJECT_ID: str = ""
    FIREBASE_DATABASE_URL: str = ""
    # Server-side ONLY — path to Firebase service account JSON file or inline JSON string
    FIREBASE_SERVICE_ACCOUNT_JSON: str = ""
    FIREBASE_FIRESTORE_SYNC_ENABLED: bool = False

    LOCAL_JWT_SECRET: str = "gridguard-dev-local-jwt-secret-change-in-production-32b"
    ALLOW_LOCAL_DEMO_AUTH: bool = True
    INITIAL_ADMIN_EMAIL: str = ""

    RATE_LIMIT_REQUESTS_PER_MINUTE: int = Field(default=300, ge=10, le=10000)
    IOT_RATE_LIMIT_PER_MINUTE: int = Field(default=300, ge=10, le=10000)
    IOT_DEVICE_HMAC_PEPPER: str = "gridguard-dev-iot-pepper-change-in-production"

    ML_MODEL_DIR: str = str(BACKEND_DIR / "models_store")
    ML_BACKEND: str = "auto"  # 'auto' | 'sklearn' | 'numpy'
    ML_MIN_TRAINING_SAMPLES: int = Field(default=30, ge=10, le=10000)
    ML_CONTAMINATION: float = Field(default=0.08, ge=0.01, le=0.4)
    SIMULATION_DEFAULT_INTERVAL_SEC: int = Field(default=5, ge=2, le=300)

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def firebase_configured(self) -> bool:
        return bool(self.FIREBASE_PROJECT_ID.strip())

    @property
    def firestore_sync_configured(self) -> bool:
        return bool(
            self.FIREBASE_PROJECT_ID.strip()
            and self.FIREBASE_SERVICE_ACCOUNT_JSON.strip()
            and self.FIREBASE_FIRESTORE_SYNC_ENABLED
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()

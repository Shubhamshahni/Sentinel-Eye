"""Application configuration using Pydantic Settings."""

import json
from functools import lru_cache
from pathlib import Path
from typing import List, Union

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """System-wide configuration settings loaded from environment or .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    APP_NAME: str = "P-Senti"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"

    HOST: str = "127.0.0.1"
    PORT: int = 8000
    API_V1_PREFIX: str = "/api/v1"

    DATA_DIR: str = "data"
    INVESTIGATIONS_DIR: str = "investigations"
    SQLITE_DB_NAME: str = "investigations.db"
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str):
            if v.startswith("[") and v.endswith("]"):
                try:
                    return json.loads(v)
                except json.JSONDecodeError:
                    pass
            return [i.strip() for i in v.split(",") if i.strip()]
        elif isinstance(v, list):
            return v
        return ["http://localhost:5173", "http://127.0.0.1:5173"]

    @property
    def base_dir(self) -> Path:
        """Absolute root directory of P-Senti repository."""
        # backend/app/core/config.py -> 4 parents up -> repo root
        return Path(__file__).resolve().parent.parent.parent.parent

    @property
    def data_path(self) -> Path:
        """Absolute path to the data storage directory."""
        return self.base_dir / self.DATA_DIR

    @property
    def raw_data_path(self) -> Path:
        """Path for raw SAR granules, AIS records, and CMEMS files."""
        return self.data_path / "raw"

    @property
    def processed_data_path(self) -> Path:
        """Path for preprocessed products and indexed datasets."""
        return self.data_path / "processed"

    @property
    def sample_data_path(self) -> Path:
        """Path for test sample fixtures."""
        return self.data_path / "sample"

    @property
    def investigations_path(self) -> Path:
        """Path for persisted investigation bundles."""
        path = self.data_path / self.INVESTIGATIONS_DIR
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def sqlite_db_path(self) -> Path:
        """Path to SQLite database file."""
        return self.data_path / self.SQLITE_DB_NAME


@lru_cache()
def get_settings() -> Settings:
    """Retrieve cached application settings instance."""
    return Settings()

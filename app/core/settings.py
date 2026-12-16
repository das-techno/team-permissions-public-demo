import json
from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime application configuration loaded from environment variables."""

    # Application
    APP_NAME: str = "FastAPI Starter Template"
    APP_DESCRIPTION: str = "Public demo to test GitHub team repository permissions"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"
    DEBUG: bool = False
    API_PREFIX: str = "/api"
    API_VERSION: str = "v1"
    DOCS_ENABLED: bool | None = None

    # CORS & Security
    CORS_ORIGINS: list[str] = Field(default_factory=list)
    SECURITY_HEADERS_ENABLED: bool = True

    # Database
    DATABASE_URL: str
    DB_ECHO: bool = False
    DB_POOL_SIZE: int = Field(default=5, ge=1)
    DB_MAX_OVERFLOW: int = Field(default=10, ge=0)
    DB_POOL_PRE_PING: bool = True

    # Authentication & JWT
    AUTH_ENABLED: bool = True
    SECRET_KEY: str = Field(min_length=16)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default=30,
        ge=1,
    )
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(
        default=7,
        ge=1,
    )
    JWT_ISSUER: str | None = None
    JWT_AUDIENCE: str | None = None
    PASSWORD_MIN_LENGTH: int = Field(default=8, ge=6, le=128)

    # Multi-tenancy
    TENANCY_ENABLED: bool = True
    DEFAULT_TENANT_SLUG: str = "default"

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: Literal["json", "console"] = "json"
    LOG_TO_FILE: bool = False
    LOG_FILE_PATH: str = "logs/app.log"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    @property
    def api_v1_prefix(self) -> str:
        return f"{self.API_PREFIX}/{self.API_VERSION}"

    @property
    def docs_enabled(self) -> bool:
        if self.DOCS_ENABLED is not None:
            return self.DOCS_ENABLED
        return self.DEBUG or self.ENVIRONMENT == "development"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> list[str]:
        if value is None or value == "":
            return []
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                return [str(origin).strip() for origin in parsed if str(origin).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(origin).strip() for origin in value if str(origin).strip()]
        raise ValueError("CORS_ORIGINS must be a JSON array or comma-separated string")

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, value: str) -> str:
        if value.strip() != value or len(value.strip()) < 16:
            raise ValueError("SECRET_KEY must be at least 16 non-whitespace characters")
        return value

    @field_validator("LOG_LEVEL")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        return value.upper().strip()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


class _LazySettings:
    """Defer Settings instantiation until first attribute access."""

    def __getattr__(self, name: str) -> Any:
        return getattr(get_settings(), name)

    def __repr__(self) -> str:
        return repr(get_settings())


settings: Settings = _LazySettings()  # type: ignore[assignment]

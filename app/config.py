"""Application configuration loaded from environment variables and `.env`."""

from functools import lru_cache
from typing import Any

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings for Backtrack."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Backtrack"
    APP_VERSION: str = "0.1.0"

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.8-flash"
    GEMINI_EMBED_MODEL: str = "gemini-embedding-001"

    # OAuth 2.0 Web client ID; when set, Google Sign-In is required for personal actions.
    GOOGLE_CLIENT_ID: str = ""

    DATABASE_URL: str = "sqlite:///data/app.db"
    MEDIA_DIR: str = "data/media"

    MATCH_SAVE_THRESHOLD: float = 0.50
    MATCH_NOTIFY_THRESHOLD: float = 0.65
    VERIFY_THRESHOLD: float = 0.70
    MAX_CLAIM_ATTEMPTS: int = 3

    MOCK_MODE: bool | None = None

    @field_validator("MOCK_MODE", mode="before")
    @classmethod
    def _empty_mock_mode_to_none(cls, value: Any) -> Any:
        """Treat blank env strings as unset so auto-detection runs cleanly."""
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @model_validator(mode="after")
    def _resolve_mock_mode(self) -> "Settings":
        """Auto-enable MOCK_MODE whenever no Gemini API key is configured."""
        if not self.GEMINI_API_KEY.strip():
            self.MOCK_MODE = True
        elif self.MOCK_MODE is None:
            self.MOCK_MODE = False
        else:
            self.MOCK_MODE = bool(self.MOCK_MODE)
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


settings: Settings = get_settings()

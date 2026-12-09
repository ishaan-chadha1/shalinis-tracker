"""Settings from the environment (a .env file locally, the Render dashboard in production).
Secrets only ever come from here: never from code or the repository."""

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # The repo's own .env, wherever the server is started from (Render sets real env vars).
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env", extra="ignore"
    )

    database_url: str = Field(default="sqlite:///./local.db", validation_alias="DATABASE_URL")
    telegram_bot_token: SecretStr | None = Field(
        default=None, validation_alias="TELEGRAM_BOT_TOKEN"
    )
    telegram_webhook_secret: SecretStr | None = Field(
        default=None, validation_alias="TELEGRAM_WEBHOOK_SECRET"
    )
    tutor_telegram_id: str = Field(default="", validation_alias="TUTOR_TELEGRAM_ID")
    gemini_api_key: SecretStr | None = Field(default=None, validation_alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.8-flash", validation_alias="GEMINI_MODEL")
    pii_key: SecretStr | None = Field(default=None, validation_alias="PII_KEY")
    hmac_key: SecretStr | None = Field(default=None, validation_alias="HMAC_KEY")
    session_secret: SecretStr | None = Field(default=None, validation_alias="SESSION_SECRET")
    public_base_url: str | None = Field(
        default=None, validation_alias=AliasChoices("PUBLIC_BASE_URL", "RENDER_EXTERNAL_URL")
    )
    timezone: str = Field(default="Asia/Kolkata", validation_alias="TIMEZONE")
    morning_at: str = Field(default="08:00", validation_alias="MORNING_AT")
    # Who gets the morning message: Telegram ids, comma-separated; empty = every tutor.
    morning_ids: str = Field(default="", validation_alias="MORNING_TO")

    @field_validator("*", mode="before")
    @classmethod
    def _strip(cls, v):
        """Values pasted into a dashboard often carry a trailing newline or spaces."""
        return v.strip() if isinstance(v, str) else v

    @property
    def morning_to(self) -> set[str]:
        ids = {x.strip() for x in self.morning_ids.split(",") if x.strip()}
        return ids or self.tutors

    @property
    def tutors(self) -> set[str]:
        """Telegram user ids allowed to use the bot (comma-separated)."""
        return {x.strip() for x in self.tutor_telegram_id.split(",") if x.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()

import enum
import os
from functools import lru_cache
from pathlib import Path
from tempfile import gettempdir
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict
from yarl import URL

TEMP_DIR = Path(gettempdir())


class LogLevel(enum.StrEnum):
    """Possible log levels."""

    NOTSET = "NOTSET"
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    FATAL = "FATAL"


class AppSettings(BaseSettings):
    """Core application settings: environment and logging."""

    # Current environment
    environment: str = "dev"

    log_level: LogLevel = LogLevel.INFO


class UsersSettings(BaseSettings):
    """Settings for the users/auth subsystem."""

    users_secret: str = os.getenv("USERS_SECRET", "")
    users_access_token_lifetime_seconds: int = 60 * 15
    users_refresh_token_lifetime_seconds: int = 60 * 60 * 24 * 30
    users_reset_password_token_lifetime_seconds: int = 60 * 60
    users_verification_token_lifetime_seconds: int = 60 * 60 * 24
    users_otp_lifetime_seconds: int = 60 * 5
    users_cookie_name: str = "gamayun_session"
    users_refresh_cookie_name: str = "gamayun_refresh"


class DatabaseSettings(BaseSettings):
    """Variables for the database."""

    db_host: str = "localhost"
    db_port: int = 5432
    db_user: str = "gamayun"
    db_pass: str = "gamayun"  # noqa: S105
    db_base: str = "gamayun"
    db_echo: bool = False

    @property
    def db_url(self) -> URL:
        """
        Assemble database URL from settings.

        :return: database URL.
        """
        return URL.build(
            scheme="postgresql+asyncpg",
            host=self.db_host,
            port=self.db_port,
            user=self.db_user,
            password=self.db_pass,
            path=f"/{self.db_base}",
        )

    @property
    def db_url_sync(self) -> URL:
        """
        Assemble a synchronous database URL for tools such as Alembic.

        :return: database URL with a sync driver.
        """
        return self.db_url.with_scheme("postgresql+psycopg")


class RedisSettings(BaseSettings):
    """Variables for Redis."""

    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_user: str | None = None
    redis_pass: str | None = None
    redis_base: int | None = None

    @property
    def redis_url(self) -> URL:
        """
        Assemble REDIS URL from settings.

        :return: redis URL.
        """
        path = ""
        if self.redis_base is not None:
            path = f"/{self.redis_base}"
        return URL.build(
            scheme="redis",
            host=self.redis_host,
            port=self.redis_port,
            user=self.redis_user,
            password=self.redis_pass,
            path=path,
        )


class TelegramSettings(BaseSettings):
    """Variables for the Telegram bot."""

    tg_bot_token: str = ""
    tg_bot_username: str = ""
    tg_mode: Literal["webhook", "polling"] = "webhook"
    tg_webhook_base_url: str = ""
    tg_webhook_path: str = ""
    tg_webhook_secret: str = ""

    def validate_webhook(self) -> None:
        """
        Check that webhook mode has everything it needs.

        :raises ValueError: if a required variable is empty in webhook mode.
        """
        if self.tg_mode != "webhook":
            return
        required = {
            "TG_WEBHOOK_BASE_URL": self.tg_webhook_base_url,
            "TG_WEBHOOK_PATH": self.tg_webhook_path,
            "TG_WEBHOOK_SECRET": self.tg_webhook_secret,
        }
        for name, value in required.items():
            if not value:
                msg = f"{name} must be set when TG_MODE is webhook"
                raise ValueError(msg)


class InviteSettings(BaseSettings):
    """Variables for invite codes."""

    invite_secret: str = ""
    invite_ttl_hours: int = 72
    invite_max_attempts_per_hour: int = 5


class AccountSettings(BaseSettings):
    """Variables for generated accounts."""

    child_email_domain: str = "gamayun.inbox"


class WebSettings(BaseSettings):
    """Variables for links into the web panel."""

    public_url: str = "http://localhost:3000"


class LLMSettings(BaseSettings):
    """Variables for the LLM provider (OpenRouter)."""

    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    llm_model_check: str = "google/gemini-3.1-pro-preview"
    llm_model_generate: str = "anthropic/claude-sonnet-5.5"
    llm_model_translate: str = "google/gemini-3.8-flash"
    llm_model_cheap: str = "google/gemini-2.5-flash-lite"
    llm_timeout_s: float = 120.0
    llm_max_concurrency: int = 4


class EmbeddingSettings(BaseSettings):
    """Variables for text embeddings (the API key is OPENROUTER_API_KEY)."""

    emb_base_url: str = "https://openrouter.ai/api/v1"
    emb_model: str = "google/gemini-embedding-2"
    emb_dim: int = 1536


class StorageSettings(BaseSettings):
    """Variables for file storage."""

    storage_backend: Literal["local", "s3"] = "local"
    storage_path: str = "./var/files"
    storage_sign_secret: str = ""
    s3_endpoint: str = ""
    s3_bucket: str = ""
    s3_key: str = ""
    s3_secret: str = ""
    file_retention_days: int = 90
    max_upload_mb: int = 50
    file_link_ttl_s: int = 3600


class TranslationSettings(BaseSettings):
    """Variables for DeepL translation."""

    deepl_api_key: str = ""
    deepl_server_url: str = "https://api-free.deepl.com"
    deepl_glossary_ids: dict[str, str] = {}


class LanguageSettings(BaseSettings):
    """Variables for content languages."""

    supported_languages: list[str] = ["ru", "sl"]


class PlanningSettings(BaseSettings):
    """Variables for week planning."""

    default_weekly_total: int = 20
    default_send_weekday: int = 0
    default_send_time: str = "07:30"
    tick_interval_s: int = 60


class CheckingSettings(BaseSettings):
    """Variables for checking submissions."""

    ai_low_confidence: float = 0.7
    retell_sentence_threshold: float = 0.6


class STTSettings(BaseSettings):
    """Variables for speech to text."""

    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    stt_model: str = "whisper-large-v3"
    stt_timeout_s: float = 60.0


class ImagingSettings(BaseSettings):
    """Variables for drawing copybook samples."""

    copybook_font_path: str = ""


class Settings(
    AppSettings,
    UsersSettings,
    DatabaseSettings,
    RedisSettings,
    TelegramSettings,
    InviteSettings,
    AccountSettings,
    WebSettings,
    LLMSettings,
    EmbeddingSettings,
    StorageSettings,
    TranslationSettings,
    LanguageSettings,
    PlanningSettings,
    CheckingSettings,
    ImagingSettings,
    STTSettings,
):
    """
    Application settings.

    Assembled from the feature-specific settings groups above; each group
    can be configured independently with environment variables.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="GAMAYUN_",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """
    Build and cache the settings instance.

    :return: cached settings instance.
    """
    return Settings()


settings = get_settings()

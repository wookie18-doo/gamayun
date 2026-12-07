import pytest

from app.config.settings import TelegramSettings

SECRET = "s"  # noqa: S105


def test_webhook_mode_requires_secret() -> None:
    """Webhook mode without a secret names the missing variable."""
    cfg = TelegramSettings(
        tg_mode="webhook",
        tg_webhook_base_url="https://x",
        tg_webhook_path="p",
        tg_webhook_secret="",
    )
    with pytest.raises(ValueError, match="TG_WEBHOOK_SECRET"):
        cfg.validate_webhook()


def test_webhook_mode_requires_base_url() -> None:
    """Webhook mode without a base url names the missing variable."""
    cfg = TelegramSettings(
        tg_mode="webhook",
        tg_webhook_path="p",
        tg_webhook_secret=SECRET,
    )
    with pytest.raises(ValueError, match="TG_WEBHOOK_BASE_URL"):
        cfg.validate_webhook()


def test_webhook_mode_complete_is_valid() -> None:
    """Fully configured webhook mode passes validation."""
    TelegramSettings(
        tg_mode="webhook",
        tg_webhook_base_url="https://x",
        tg_webhook_path="p",
        tg_webhook_secret=SECRET,
    ).validate_webhook()


def test_polling_mode_needs_no_webhook_settings() -> None:
    """Polling mode skips webhook validation."""
    TelegramSettings(tg_mode="polling").validate_webhook()

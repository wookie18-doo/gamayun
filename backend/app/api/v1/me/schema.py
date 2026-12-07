import uuid

from pydantic import BaseModel, ConfigDict


class MeRead(BaseModel):
    """Represents the current user's account."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    username: str
    first_name: str
    last_name: str
    phone: str | None
    family_id: uuid.UUID
    role: str
    is_verified: bool
    telegram_id: int | None
    timezone: str
    locale: str
    notify_submissions: bool
    notify_weekly: bool


class MeUpdate(BaseModel):
    """Represents a partial update of the current user's account."""

    username: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    phone: str | None = None
    timezone: str | None = None
    locale: str | None = None
    notify_submissions: bool | None = None
    notify_weekly: bool | None = None


class TelegramLinkRead(BaseModel):
    """Represents a one-time Telegram binding link."""

    deep_link: str
    expires_in_seconds: int

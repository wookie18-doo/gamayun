import uuid

from pydantic import BaseModel


class UserDTO(BaseModel):
    """User as seen by services' callers."""

    id: uuid.UUID
    email: str
    username: str
    first_name: str
    last_name: str
    family_id: uuid.UUID
    role: str
    is_active: bool
    is_verified: bool


class ProfileDTO(BaseModel):
    """The user's own account with personal settings."""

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


class ProfileUpdate(BaseModel):
    """Self-service profile changes; only the fields that were set apply."""

    username: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    phone: str | None = None
    timezone: str | None = None
    locale: str | None = None
    notify_submissions: bool | None = None
    notify_weekly: bool | None = None

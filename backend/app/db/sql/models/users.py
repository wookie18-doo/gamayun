import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlmodel import Field

from app.db.sql.base import Base


class User(Base, table=True):
    """Represents a user entity."""

    __tablename__ = "user"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    email: str = Field(max_length=320, unique=True, index=True)
    hashed_password: str = Field(max_length=1024)
    is_active: bool = Field(default=True)
    is_superuser: bool = Field(default=False)
    is_verified: bool = Field(default=False)
    otp_hash: str | None = Field(default=None, max_length=1024)
    otp_expires_at: datetime | None = Field(default=None)
    phone: str | None = Field(default=None, max_length=32, unique=True)
    username: str = Field(max_length=150, unique=True)
    first_name: str = Field(max_length=150)
    last_name: str = Field(max_length=150)
    family_id: uuid.UUID = Field(foreign_key="family.id", index=True)
    role_id: int = Field(foreign_key="role.id")
    telegram_id: int | None = Field(
        default=None,
        unique=True,
        index=True,
        sa_type=sa.BigInteger,
    )
    timezone: str = Field(
        default="UTC", max_length=64, sa_column_kwargs={"server_default": "UTC"}
    )
    locale: str = Field(
        default="ru", max_length=16, sa_column_kwargs={"server_default": "ru"}
    )
    notify_submissions: bool = Field(
        default=True, sa_column_kwargs={"server_default": sa.true()}
    )
    notify_weekly: bool = Field(
        default=True, sa_column_kwargs={"server_default": sa.true()}
    )

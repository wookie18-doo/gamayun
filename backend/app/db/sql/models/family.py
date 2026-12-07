import uuid
from datetime import datetime
from datetime import time as dt_time

import sqlalchemy as sa
from sqlmodel import Field

from app.db.sql.base import Base
from app.db.sql.models.enums import Grade, Language, pg_enum


class Family(Base, table=True):
    """A family: the tenant that owns every child-facing object."""

    __tablename__ = "family"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(max_length=200)
    timezone: str = Field(default="UTC", max_length=64)


class ChildProfile(Base, table=True):
    """Study settings of a child user."""

    __tablename__ = "child_profile"

    user_id: uuid.UUID = Field(foreign_key="user.id", primary_key=True)
    grade: Grade = Field(sa_column=sa.Column(pg_enum(Grade, "grade"), nullable=False))
    language: Language = Field(
        default=Language.RU,
        sa_column=sa.Column(
            pg_enum(Language, "language"),
            nullable=False,
            server_default=Language.RU.value,
        ),
    )
    weekly_total: int = Field(default=10)
    draft_weekday: int = Field(default=4)
    draft_time: dt_time = Field(default=dt_time(18, 0))
    send_weekday: int = Field(default=6)
    send_time: dt_time = Field(default=dt_time(18, 0))
    use_generated: bool = Field(default=True)


class ChildReminder(Base, table=True):
    """One weekly reminder slot of a child."""

    __tablename__ = "child_reminder"
    __table_args__ = (sa.UniqueConstraint("child_id", "weekday", "time"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    child_id: uuid.UUID = Field(foreign_key="user.id", index=True)
    weekday: int
    time: dt_time


class Invite(Base, table=True):
    """A one-time invite code, stored only as a keyed hash."""

    __tablename__ = "invite"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    family_id: uuid.UUID = Field(foreign_key="family.id", index=True)
    role_id: int = Field(foreign_key="role.id")
    target_user_id: uuid.UUID | None = Field(default=None, foreign_key="user.id")
    code_hash: str = Field(max_length=128, unique=True, index=True)
    expires_at: datetime = Field(
        sa_column=sa.Column(sa.DateTime(timezone=True), nullable=False)
    )
    used_at: datetime | None = Field(
        default=None, sa_column=sa.Column(sa.DateTime(timezone=True), nullable=True)
    )
    used_by: uuid.UUID | None = Field(default=None, foreign_key="user.id")
    revoked_at: datetime | None = Field(
        default=None, sa_column=sa.Column(sa.DateTime(timezone=True), nullable=True)
    )
    created_by: uuid.UUID = Field(foreign_key="user.id")

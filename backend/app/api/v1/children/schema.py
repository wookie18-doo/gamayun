import uuid
from datetime import time as dt_time

from pydantic import BaseModel, ConfigDict, Field

from app.db.sql.models.enums import Grade, Language


class ChildCreate(BaseModel):
    """Represents a child creation payload."""

    first_name: str
    last_name: str
    grade: Grade


class ChildRead(BaseModel):
    """Represents a created child."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    username: str
    first_name: str
    last_name: str
    family_id: uuid.UUID
    role: str
    is_active: bool
    is_verified: bool


class ReminderSchema(BaseModel):
    """Represents one weekly reminder slot; weekday 0 is Monday."""

    model_config = ConfigDict(from_attributes=True)

    weekday: int = Field(ge=0, le=6)
    time: dt_time


class ChildProfileUpdate(BaseModel):
    """Represents a partial update of a child's study settings."""

    grade: Grade | None = None
    language: Language | None = None
    weekly_total: int | None = None
    draft_weekday: int | None = None
    draft_time: dt_time | None = None
    send_weekday: int | None = None
    send_time: dt_time | None = None
    use_generated: bool | None = None
    reminders: list[ReminderSchema] | None = None


class ChildProfileRead(BaseModel):
    """Represents a child's study settings."""

    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    grade: Grade
    language: Language
    weekly_total: int
    draft_weekday: int
    draft_time: dt_time
    send_weekday: int
    send_time: dt_time
    use_generated: bool
    reminders: list[ReminderSchema]

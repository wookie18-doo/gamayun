import uuid
from datetime import time as dt_time

from pydantic import BaseModel

from app.db.sql.models.enums import Grade, Language


class ReminderDTO(BaseModel):
    """One weekly reminder slot; weekday 0 is Monday."""

    weekday: int
    time: dt_time


class ChildProfileDTO(BaseModel):
    """Study settings of a child with the reminder slots."""

    user_id: uuid.UUID
    grade: Grade
    language: Language
    weekly_total: int
    draft_weekday: int
    draft_time: dt_time
    send_weekday: int
    send_time: dt_time
    use_generated: bool
    reminders: list[ReminderDTO]


class ChildProfileUpdate(BaseModel):
    """Child profile changes; only the fields that were set apply."""

    grade: Grade | None = None
    language: Language | None = None
    weekly_total: int | None = None
    draft_weekday: int | None = None
    draft_time: dt_time | None = None
    send_weekday: int | None = None
    send_time: dt_time | None = None
    use_generated: bool | None = None
    reminders: list[ReminderDTO] | None = None


class ChildProfileSummary(BaseModel):
    """The part of a child's profile shown in a member list."""

    grade: Grade
    language: Language
    weekly_total: int

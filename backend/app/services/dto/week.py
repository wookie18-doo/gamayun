import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.db.sql.models.enums import AssignmentStatus, Grade, Language, Track, WeekStatus
from app.services.dto.exercise import ExerciseDTO, ExerciseUpdate


class AssignmentDTO(BaseModel):
    """A task of a week with its exercise card."""

    id: uuid.UUID
    week_id: uuid.UUID
    child_id: uuid.UUID
    position: int
    status: AssignmentStatus
    locked: bool
    carried: bool
    carried_from_id: uuid.UUID | None
    translated: bool
    subject_code: str
    task_type_code: str
    exercise: ExerciseDTO


class ShortfallDTO(BaseModel):
    """Tasks the draft could not fill from the base."""

    subject_code: str
    task_type_code: str
    missing: int


class WeekDTO(BaseModel):
    """A child's week with its assignments."""

    id: uuid.UUID
    family_id: uuid.UUID
    child_id: uuid.UUID
    starts_on: date
    status: WeekStatus
    approved_by: uuid.UUID | None
    approved_at: datetime | None
    send_at: datetime | None
    sent_at: datetime | None
    closed_at: datetime | None
    assignments: list[AssignmentDTO] = Field(default_factory=list)
    shortfalls: list[ShortfallDTO] = Field(default_factory=list)


class WeekSummaryDTO(BaseModel):
    """A week without its assignments, for listings."""

    id: uuid.UUID
    child_id: uuid.UUID
    starts_on: date
    status: WeekStatus
    send_at: datetime | None
    total: int
    done: int
    carried: int = 0
    not_done: int = 0


class Wish(BaseModel):
    """What a parent wants instead of a task; every field is optional."""

    level_delta: int = Field(default=0, ge=-9, le=9)
    task_type_code: str | None = None
    topic_code: str | None = None
    task_type_id: int | None = Field(
        default=None,
        description="Deprecated, use task_type_code.",
        json_schema_extra={"deprecated": True},
    )
    topic_id: int | None = Field(
        default=None,
        description="Deprecated, use topic_code.",
        json_schema_extra={"deprecated": True},
    )
    grade: Grade | None = None
    track: Track | None = None
    language: Language | None = None
    note: str | None = Field(default=None, max_length=500)


class AssignmentPatch(BaseModel):
    """Changes to one task of a draft week; only the set fields apply."""

    locked: bool | None = None
    exercise: ExerciseUpdate | None = None


import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.api.v1.exercises.schema import ExerciseRead, to_exercise_read
from app.db.sql.models.enums import AssignmentStatus, WeekStatus
from app.services.dto.week import AssignmentDTO, ShortfallDTO, WeekDTO
from app.services.file_links import FileLinks


class AssignmentRead(BaseModel):
    """Represents a task of a week with its exercise card."""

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
    exercise: ExerciseRead


class WeekRead(BaseModel):
    """Represents a week with its assignments and unfilled places."""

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
    assignments: list[AssignmentRead]
    shortfalls: list[ShortfallDTO]


class WeekCreate(BaseModel):
    """Represents a request to build the draft of a week."""

    starts_on: date


class ApproveRequest(BaseModel):
    """Represents an approval; no time (or a past one) sends the week now."""

    send_at: datetime | None = None


class RescheduleRequest(BaseModel):
    """Represents a new sending time for a scheduled week."""

    send_at: datetime


class AssignmentAdd(BaseModel):
    """Represents an exercise to add to a draft week."""

    exercise_id: uuid.UUID = Field(description="Exercise the family may see.")


async def to_assignment_read(dto: AssignmentDTO, links: FileLinks) -> AssignmentRead:
    """
    Convert an assignment DTO, turning exercise media keys into signed links.

    :param dto: assignment from the service.
    :param links: link builder.
    :return: API representation.
    """
    return AssignmentRead(
        **dto.model_dump(exclude={"exercise"}),
        exercise=await to_exercise_read(dto.exercise, links),
    )


async def to_week_read(dto: WeekDTO, links: FileLinks) -> WeekRead:
    """
    Convert a week DTO.

    :param dto: week from the service.
    :param links: link builder.
    :return: API representation.
    """
    return WeekRead(
        **dto.model_dump(exclude={"assignments"}),
        assignments=[await to_assignment_read(item, links) for item in dto.assignments],
    )

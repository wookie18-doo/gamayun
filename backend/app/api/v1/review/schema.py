import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.api.v1.exercises.schema import ExerciseRead, to_exercise_read
from app.db.sql.models.enums import SubmissionKind
from app.services.dto.checking import ReviewItemDTO, VerdictDTO
from app.services.file_links import FileLinks

_BULK_MAX = 200


class ReviewItemRead(BaseModel):
    """Represents a task waiting for the parent; files are signed links."""

    assignment_id: uuid.UUID
    week_id: uuid.UUID
    child_id: uuid.UUID
    child_name: str
    subject_code: str
    task_type_code: str
    exercise: ExerciseRead
    submission_id: uuid.UUID | None
    kind: SubmissionKind | None
    file_urls: list[str]
    transcript: str | None
    ai: VerdictDTO | None
    needs_attention: bool
    submitted_at: datetime | None


class ConfirmAiRequest(BaseModel):
    """Represents a batch confirmation of AI verdicts."""

    ids: list[uuid.UUID] = Field(min_length=1, max_length=_BULK_MAX)


async def to_review_item_read(dto: ReviewItemDTO, links: FileLinks) -> ReviewItemRead:
    """
    Convert a review item, replacing storage keys with signed links.

    :param dto: item from the service.
    :param links: link builder.
    :return: API representation.
    """
    return ReviewItemRead(
        **dto.model_dump(exclude={"exercise", "file_keys"}),
        exercise=await to_exercise_read(dto.exercise, links),
        file_urls=await links.urls_for(dto.file_keys),
    )

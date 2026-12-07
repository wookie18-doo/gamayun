import uuid
from typing import Any

from pydantic import BaseModel, Field

from app.db.sql.models.enums import (
    ExerciseOrigin,
    ExerciseStatus,
    Grade,
    Language,
    Track,
)
from app.services.dto.exercise import ExerciseDTO
from app.services.file_links import FileLinks

_BULK_MAX = 500
_PROMPT_COUNT_MAX = 20


class ExerciseRead(BaseModel):
    """Represents an exercise; pictures are signed links, not storage keys."""

    id: uuid.UUID
    family_id: uuid.UUID | None
    book_id: uuid.UUID | None
    book_page_id: uuid.UUID | None
    number_in_book: str | None
    subject_code: str
    task_type_code: str
    topic_code: str | None
    grade: Grade
    track: Track
    level: int
    language: Language
    status: ExerciseStatus
    origin: ExerciseOrigin
    parent_exercise_id: uuid.UUID | None
    body: dict[str, Any]
    answer: dict[str, Any] | None
    solution: str | None
    hints: list[str]
    needs_answer: bool
    media_urls: list[str]
    answer_media_urls: list[str]


class ExerciseUpdate(BaseModel):
    """Represents the fields of an exercise a parent may change."""

    body: dict[str, Any] | None = None
    answer: dict[str, Any] | None = None
    solution: str | None = None
    hints: list[str] | None = None
    level: int | None = Field(default=None, ge=1, le=10)
    topic_code: str | None = None
    task_type_code: str | None = None
    grade: Grade | None = None
    track: Track | None = None
    language: Language | None = None


class BulkApprove(BaseModel):
    """Represents a bulk approval request."""

    ids: list[uuid.UUID] = Field(min_length=1, max_length=_BULK_MAX)


class TranslationRequest(BaseModel):
    """Represents a request to translate an exercise."""

    language: str = Field(min_length=2, max_length=5)


class VariantRequest(BaseModel):
    """Represents a request for a new exercise like an existing one."""

    hint: str | None = Field(default=None, max_length=500)
    level_delta: int = Field(default=0, ge=-9, le=9)


async def to_exercise_read(dto: ExerciseDTO, links: FileLinks) -> ExerciseRead:
    """
    Convert an exercise DTO, replacing media keys with signed links.

    :param dto: exercise from the service.
    :param links: link builder.
    :return: API representation.
    """
    return ExerciseRead(
        **dto.model_dump(exclude={"media", "answer_media"}),
        media_urls=await links.urls_for(dto.media),
        answer_media_urls=await links.urls_for(dto.answer_media),
    )


class BulkReject(BaseModel):
    """Represents a bulk rejection request."""

    ids: list[uuid.UUID] = Field(min_length=1, max_length=_BULK_MAX)


class PromptGenerateRequest(BaseModel):
    """Represents a request to write exercises from the parent's own prompt."""

    subject_code: str
    prompt: str = Field(min_length=1, max_length=4000)
    count: int = Field(default=5, ge=1, le=_PROMPT_COUNT_MAX)
    task_type_code: str | None = None
    grade: Grade
    track: Track = Track.REGULAR
    level: int = Field(default=5, ge=1, le=10)
    language: Language

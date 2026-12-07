import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.db.sql.models.enums import (
    AssignmentStatus,
    ParentGrade,
    SubmissionKind,
    VerdictResult,
    VerdictSource,
)
from app.services.dto.exercise import ExerciseDTO

MAX_FILES = 20


class FileRef(BaseModel):
    """A file of a submission, already stored."""

    storage_key: str = Field(max_length=500)
    mime: str = Field(max_length=100)
    tg_file_unique_id: str | None = Field(default=None, max_length=100)


class SubmitInput(BaseModel):
    """What a child hands in: tasks, files and their kind."""

    assignment_ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_FILES)
    files: list[FileRef] = Field(min_length=1, max_length=MAX_FILES)
    kind: SubmissionKind
    tg_message_id: int | None = None


class SubmissionDTO(BaseModel):
    """A stored submission."""

    id: uuid.UUID
    child_id: uuid.UUID
    kind: SubmissionKind
    assignment_ids: list[uuid.UUID]
    file_keys: list[str]
    created_at: datetime


class VerdictDTO(BaseModel):
    """A verdict of the AI or of a parent."""

    id: uuid.UUID
    assignment_id: uuid.UUID
    submission_id: uuid.UUID | None
    source: VerdictSource
    result: VerdictResult
    grade: ParentGrade | None
    confidence: float | None
    is_final: bool
    comment: str | None
    details: dict[str, Any]
    created_at: datetime


class ReviewItemDTO(BaseModel):
    """A task waiting for the parent's decision."""

    assignment_id: uuid.UUID
    week_id: uuid.UUID
    child_id: uuid.UUID
    child_name: str
    subject_code: str
    task_type_code: str
    exercise: ExerciseDTO
    submission_id: uuid.UUID | None
    kind: SubmissionKind | None
    file_keys: list[str]
    transcript: str | None
    ai: VerdictDTO | None
    needs_attention: bool
    submitted_at: datetime | None


class ResultInput(BaseModel):
    """The parent's own result for a task."""

    result: VerdictResult
    grade: ParentGrade | None = None
    comment: str | None = Field(default=None, max_length=1000)


class AssignmentResultDTO(BaseModel):
    """A task after the parent's decision."""

    assignment_id: uuid.UUID
    status: AssignmentStatus
    verdict: VerdictDTO

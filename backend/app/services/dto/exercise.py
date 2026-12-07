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

NEEDS_ANSWER_KEY = "needs_answer"


class ExerciseDTO(BaseModel):
    """Exercise as seen by services' callers."""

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
    translation_of_id: uuid.UUID | None = None
    body: dict[str, Any]
    answer: dict[str, Any] | None
    solution: str | None
    hints: list[str]
    needs_answer: bool
    media: list[str] = Field(default_factory=list)
    answer_media: list[str] = Field(default_factory=list)


class ExerciseUpdate(BaseModel):
    """Fields a parent may change; only the ones that are set are applied."""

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


class ExerciseFilters(BaseModel):
    """Filters of an exercise listing; all are optional and ANDed."""

    book_id: uuid.UUID | None = None
    book_page_id: uuid.UUID | None = None
    status: ExerciseStatus | None = None
    subject_code: str | None = None
    task_type_code: str | None = None
    grade: Grade | None = None
    track: Track | None = None
    language: Language | None = None
    q: str | None = None
    limit: int = Field(default=100, ge=1, le=500)
    offset: int = Field(default=0, ge=0)


def answer_needs_input(
    answer: dict[str, Any] | None, *, has_answer_media: bool = False
) -> bool:
    """
    Tell whether an exercise still waits for a parent-provided answer.

    :param answer: ``exercise.answer`` value.
    :param has_answer_media: the exercise has an answer picture, which answers
        a task that cannot be answered in text, such as a drawing.
    :return: True if the answer is missing or flagged as unknown and there is
        no answer picture either.
    """
    if has_answer_media:
        return False
    return answer is None or bool(answer.get(NEEDS_ANSWER_KEY))

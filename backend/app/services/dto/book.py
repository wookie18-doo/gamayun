import enum
import uuid

from pydantic import BaseModel

from app.db.sql.models.enums import (
    BookStatus,
    BookVisibility,
    Grade,
    Language,
    PageKind,
    Track,
)
from app.services.dto.exercise import ExerciseDTO


class BookScope(enum.StrEnum):
    """Which books a listing covers."""

    FAMILY = "family"
    PUBLIC = "public"
    ALL = "all"


class BookDTO(BaseModel):
    """Book as seen by services' callers."""

    id: uuid.UUID
    family_id: uuid.UUID
    uploaded_by: uuid.UUID | None
    visibility: BookVisibility
    title: str
    author: str | None
    subject_code: str
    grade: Grade
    track: Track
    language: Language
    status: BookStatus
    pages_count: int


class BookPageDTO(BaseModel):
    """One book page with the exercises extracted from it."""

    book_id: uuid.UUID
    page_no: int
    kind: PageKind | None
    image_key: str
    text: str | None
    exercises: list[ExerciseDTO]


class BookChanges(BaseModel):
    """Changes of a book; ``None`` keeps a field, a blank author clears it."""

    visibility: BookVisibility | None = None
    title: str | None = None
    author: str | None = None
    grade: Grade | None = None
    track: Track | None = None
    language: Language | None = None

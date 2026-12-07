import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.exercises.schema import ExerciseRead, to_exercise_read
from app.db.sql.models.enums import (
    BookStatus,
    BookVisibility,
    Grade,
    Language,
    PageKind,
    Track,
)
from app.services.dto.book import BookPageDTO
from app.services.file_links import FileLinks


class BookRead(BaseModel):
    """Represents a book."""

    model_config = ConfigDict(from_attributes=True)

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


class BookUpdate(BaseModel):
    """Represents a book change; unset fields stay as they are."""

    visibility: BookVisibility | None = None
    title: str | None = None
    author: str | None = None
    grade: Grade | None = None
    track: Track | None = None
    language: Language | None = None


class BookPageRead(BaseModel):
    """Represents a page with its exercises; the image is a signed link."""

    book_id: uuid.UUID
    page_no: int
    kind: PageKind | None
    image_url: str
    text: str | None
    exercises: list[ExerciseRead]


async def to_page_read(dto: BookPageDTO, links: FileLinks) -> BookPageRead:
    """
    Convert a page DTO, replacing storage keys with signed links.

    :param dto: page from the service.
    :param links: link builder.
    :return: API representation.
    """
    return BookPageRead(
        book_id=dto.book_id,
        page_no=dto.page_no,
        kind=dto.kind,
        image_url=await links.url_for(dto.image_key),
        text=dto.text,
        exercises=[await to_exercise_read(e, links) for e in dto.exercises],
    )


class TranslationRequest(BaseModel):
    """Represents a request to translate a whole book."""

    language: str = Field(min_length=2, max_length=5)

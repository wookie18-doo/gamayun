import uuid

from pydantic import BaseModel, Field

from app.db.sql.models.enums import Grade, Language


class TypeShareDTO(BaseModel):
    """Share of a task type inside its subject, in percent."""

    task_type_code: str
    percent: int = Field(ge=0, le=100)


class LanguageShareDTO(BaseModel):
    """Share of a language inside a subject, in percent."""

    language: Language
    percent: int = Field(ge=0, le=100)


class SubjectShareDTO(BaseModel):
    """Plan of one subject: share, target grade, olympiad share, mixes."""

    subject_code: str
    percent: int = Field(ge=0, le=100)
    grade: Grade | None = None
    olympiad_percent: int | None = Field(default=None, ge=0, le=100)
    task_types: list[TypeShareDTO] = Field(default_factory=list)
    languages: list[LanguageShareDTO] = Field(default_factory=list)


class CellPreviewDTO(BaseModel):
    """How many tasks a subject x task type cell gets per week."""

    subject_code: str
    task_type_code: str
    quota: int


class PlanDTO(BaseModel):
    """A child's week plan with the resulting per-cell counts."""

    child_id: uuid.UUID
    weekly_total: int
    use_generated: bool
    subjects: list[SubjectShareDTO]
    excluded_book_ids: list[uuid.UUID]
    cells: list[CellPreviewDTO]


class PlanUpdate(BaseModel):
    """Full replacement of a child's plan."""

    weekly_total: int = Field(ge=1, le=200)
    subjects: list[SubjectShareDTO]
    excluded_book_ids: list[uuid.UUID] = Field(default_factory=list)
    use_generated: bool | None = None

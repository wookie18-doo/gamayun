import uuid

import sqlalchemy as sa
from sqlmodel import Field

from app.db.sql.base import Base
from app.db.sql.models.enums import (
    BookStatus,
    BookVisibility,
    Grade,
    Language,
    PageKind,
    Track,
    pg_enum,
)


class Book(Base, table=True):
    """An uploaded workbook owned by one family."""

    __tablename__ = "book"
    __table_args__ = (
        sa.Index(
            "ix_book_visibility_subject_grade_language",
            "visibility",
            "subject_id",
            "grade",
            "language",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    family_id: uuid.UUID = Field(
        foreign_key="family.id", index=True, ondelete="CASCADE"
    )
    uploaded_by: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL"
    )
    visibility: BookVisibility = Field(
        default=BookVisibility.FAMILY,
        sa_column=sa.Column(
            pg_enum(BookVisibility, "book_visibility"),
            nullable=False,
            server_default=BookVisibility.FAMILY.value,
        ),
    )
    title: str = Field(max_length=300)
    author: str | None = Field(default=None, max_length=300)
    subject_id: int = Field(foreign_key="subject.id")
    grade: Grade = Field(sa_column=sa.Column(pg_enum(Grade, "grade"), nullable=False))
    track: Track = Field(
        default=Track.REGULAR,
        sa_column=sa.Column(
            pg_enum(Track, "track"),
            nullable=False,
            server_default=Track.REGULAR.value,
        ),
    )
    language: Language = Field(
        sa_column=sa.Column(pg_enum(Language, "language"), nullable=False)
    )
    file_key: str = Field(max_length=500)
    status: BookStatus = Field(
        default=BookStatus.UPLOADED,
        sa_column=sa.Column(
            pg_enum(BookStatus, "book_status"),
            nullable=False,
            server_default=BookStatus.UPLOADED.value,
        ),
    )
    pages_count: int = Field(default=0, sa_column_kwargs={"server_default": "0"})
    translation_of_id: uuid.UUID | None = Field(
        default=None, foreign_key="book.id", ondelete="SET NULL"
    )


class BookPage(Base, table=True):
    """One scanned page of a book with its recognized text."""

    __tablename__ = "book_page"
    __table_args__ = (sa.UniqueConstraint("book_id", "page_no"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    book_id: uuid.UUID = Field(foreign_key="book.id", index=True, ondelete="CASCADE")
    page_no: int
    kind: PageKind | None = Field(
        default=None,
        sa_column=sa.Column(pg_enum(PageKind, "page_kind"), nullable=True),
    )
    image_key: str = Field(max_length=500)
    text: str | None = Field(
        default=None, sa_column=sa.Column(sa.Text(), nullable=True)
    )

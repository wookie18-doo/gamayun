import uuid
from typing import Any

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from app.db.sql.base import Base
from app.db.sql.models.enums import (
    EmbeddingPurpose,
    ExerciseOrigin,
    ExerciseStatus,
    Grade,
    Language,
    Track,
    pg_enum,
)

EMBEDDING_DIM = 1536


class Exercise(Base, table=True):
    """A task: from a book, generated, edited or translated."""

    __tablename__ = "exercise"
    __table_args__ = (
        sa.UniqueConstraint(
            "translation_of_id",
            "language",
            "family_id",
            name="uq_exercise_translation_of_language_family",
        ),
        sa.CheckConstraint("level BETWEEN 1 AND 10", name="ck_exercise_level"),
        sa.Index(
            "ix_exercise_selection",
            "subject_id",
            "task_type_id",
            "grade",
            "track",
            "language",
            "status",
            "level",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    family_id: uuid.UUID | None = Field(
        default=None, foreign_key="family.id", index=True, ondelete="CASCADE"
    )
    book_id: uuid.UUID | None = Field(
        default=None, foreign_key="book.id", index=True, ondelete="SET NULL"
    )
    book_page_id: uuid.UUID | None = Field(
        default=None, foreign_key="book_page.id", ondelete="SET NULL"
    )
    number_in_book: str | None = Field(default=None, max_length=32)
    subject_id: int = Field(foreign_key="subject.id")
    task_type_id: int = Field(foreign_key="task_type.id")
    topic_id: int | None = Field(default=None, foreign_key="topic.id")
    grade: Grade = Field(sa_column=sa.Column(pg_enum(Grade, "grade"), nullable=False))
    track: Track = Field(
        default=Track.REGULAR,
        sa_column=sa.Column(
            pg_enum(Track, "track"),
            nullable=False,
            server_default=Track.REGULAR.value,
        ),
    )
    level: int = Field(default=1, sa_column_kwargs={"server_default": "1"})
    language: Language = Field(
        sa_column=sa.Column(pg_enum(Language, "language"), nullable=False)
    )
    status: ExerciseStatus = Field(
        default=ExerciseStatus.CANDIDATE,
        sa_column=sa.Column(
            pg_enum(ExerciseStatus, "exercise_status"),
            nullable=False,
            server_default=ExerciseStatus.CANDIDATE.value,
        ),
    )
    origin: ExerciseOrigin = Field(
        sa_column=sa.Column(pg_enum(ExerciseOrigin, "exercise_origin"), nullable=False)
    )
    parent_exercise_id: uuid.UUID | None = Field(
        default=None, foreign_key="exercise.id", ondelete="SET NULL"
    )
    translation_of_id: uuid.UUID | None = Field(
        default=None, foreign_key="exercise.id", ondelete="SET NULL"
    )
    body: dict[str, Any] = Field(sa_column=sa.Column(JSONB, nullable=False))
    answer: dict[str, Any] | None = Field(
        default=None, sa_column=sa.Column(JSONB, nullable=True)
    )
    solution: str | None = Field(default=None, sa_column=sa.Column(sa.Text()))
    hints: list[str] = Field(
        default_factory=list,
        sa_column=sa.Column(
            sa.ARRAY(sa.Text()), nullable=False, server_default=sa.text("'{}'")
        ),
    )


class ExerciseMedia(Base, table=True):
    """A picture or other file attached to an exercise."""

    __tablename__ = "exercise_media"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    exercise_id: uuid.UUID = Field(
        foreign_key="exercise.id", index=True, ondelete="CASCADE"
    )
    position: int = Field(default=0)
    storage_key: str = Field(max_length=500)
    mime: str = Field(max_length=100)
    # An answer picture is for the parent only; the child never gets it
    is_answer: bool = Field(
        default=False, sa_column_kwargs={"server_default": sa.false()}
    )


class ExerciseEmbedding(Base, table=True):
    """An embedding of a retelling text; compared within one exercise only."""

    __tablename__ = "exercise_embedding"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    exercise_id: uuid.UUID = Field(
        foreign_key="exercise.id", index=True, ondelete="CASCADE"
    )
    purpose: EmbeddingPurpose = Field(
        sa_column=sa.Column(
            pg_enum(EmbeddingPurpose, "embedding_purpose"), nullable=False
        )
    )
    idx: int = Field(default=0)
    text: str = Field(sa_column=sa.Column(sa.Text(), nullable=False))
    model: str = Field(max_length=100)
    dim: int = Field(default=EMBEDDING_DIM)
    vector: list[float] = Field(sa_type=Vector(EMBEDDING_DIM))

import uuid

import sqlalchemy as sa
from sqlmodel import Field

from app.db.sql.base import Base
from app.db.sql.models.enums import Grade, Language, pg_enum


class PlanShare(Base, table=True):
    """Share of a child's week given to a subject or a task type."""

    __tablename__ = "plan_share"
    __table_args__ = (
        sa.UniqueConstraint("child_id", "subject_id", "task_type_id"),
        # NULLs are distinct in a unique constraint, so cover them separately
        sa.Index(
            "uq_plan_share_child_subject_no_type",
            "child_id",
            "subject_id",
            unique=True,
            postgresql_where=sa.text("task_type_id IS NULL"),
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    child_id: uuid.UUID = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    subject_id: int = Field(foreign_key="subject.id")
    task_type_id: int | None = Field(default=None, foreign_key="task_type.id")
    percent: int
    grade: Grade | None = Field(
        default=None, sa_column=sa.Column(pg_enum(Grade, "grade"), nullable=True)
    )
    olympiad_percent: int | None = Field(default=None)


class PlanLanguage(Base, table=True):
    """Share of a language inside a subject of a child's plan."""

    __tablename__ = "plan_language"
    __table_args__ = (sa.UniqueConstraint("child_id", "subject_id", "language"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    child_id: uuid.UUID = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    subject_id: int = Field(foreign_key="subject.id")
    language: Language = Field(
        sa_column=sa.Column(pg_enum(Language, "language"), nullable=False)
    )
    percent: int


class PlanBookExclusion(Base, table=True):
    """A book a child's plan must not draw tasks from."""

    __tablename__ = "plan_book_exclusion"

    child_id: uuid.UUID = Field(
        foreign_key="user.id", primary_key=True, ondelete="CASCADE"
    )
    book_id: uuid.UUID = Field(
        foreign_key="book.id", primary_key=True, ondelete="CASCADE"
    )

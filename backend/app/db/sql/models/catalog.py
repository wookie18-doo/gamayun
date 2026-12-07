import sqlalchemy as sa
from sqlmodel import Field

from app.db.sql.base import Base
from app.db.sql.models.enums import CheckMode, SubmissionKind, pg_enum


class Subject(Base, table=True):
    """A school subject handled by one subject module."""

    __tablename__ = "subject"

    id: int | None = Field(default=None, primary_key=True)
    code: str = Field(max_length=64, unique=True)
    name: str = Field(max_length=200)
    is_enabled: bool = Field(
        default=True, sa_column_kwargs={"server_default": sa.true()}
    )


class TaskType(Base, table=True):
    """A kind of task inside a subject."""

    __tablename__ = "task_type"
    __table_args__ = (sa.UniqueConstraint("subject_id", "code"),)

    id: int | None = Field(default=None, primary_key=True)
    subject_id: int = Field(foreign_key="subject.id", index=True)
    code: str = Field(max_length=64)
    name: str = Field(max_length=200)
    check_mode: CheckMode = Field(
        sa_column=sa.Column(pg_enum(CheckMode, "check_mode"), nullable=False)
    )
    submission_kind: SubmissionKind = Field(
        sa_column=sa.Column(pg_enum(SubmissionKind, "submission_kind"), nullable=False)
    )
    translatable: bool = Field(default=False)
    is_enabled: bool = Field(
        default=True, sa_column_kwargs={"server_default": sa.true()}
    )


class Topic(Base, table=True):
    """A node of the topic tree of a subject."""

    __tablename__ = "topic"
    __table_args__ = (sa.UniqueConstraint("subject_id", "code"),)

    id: int | None = Field(default=None, primary_key=True)
    subject_id: int = Field(foreign_key="subject.id", index=True)
    parent_id: int | None = Field(default=None, foreign_key="topic.id", index=True)
    code: str = Field(max_length=64)
    name: str = Field(max_length=200)

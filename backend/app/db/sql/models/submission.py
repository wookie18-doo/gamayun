import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from app.db.sql.base import Base
from app.db.sql.models.enums import (
    ParentGrade,
    SubmissionKind,
    VerdictResult,
    VerdictSource,
    pg_enum,
)


class Submission(Base, table=True):
    """A hand-in of one or more assignments by a child."""

    __tablename__ = "submission"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    family_id: uuid.UUID = Field(
        foreign_key="family.id", index=True, ondelete="CASCADE"
    )
    child_id: uuid.UUID = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    kind: SubmissionKind = Field(
        sa_column=sa.Column(pg_enum(SubmissionKind, "submission_kind"), nullable=False)
    )
    tg_message_id: int | None = Field(
        default=None, sa_column=sa.Column(sa.BigInteger(), nullable=True)
    )


class SubmissionFile(Base, table=True):
    """A photo or voice file of a submission."""

    __tablename__ = "submission_file"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    submission_id: uuid.UUID = Field(
        foreign_key="submission.id", index=True, ondelete="CASCADE"
    )
    storage_key: str = Field(max_length=500)
    mime: str = Field(max_length=100)
    tg_file_unique_id: str | None = Field(default=None, max_length=100)
    transcript: str | None = Field(default=None, sa_column=sa.Column(sa.Text()))


class SubmissionItem(Base, table=True):
    """Link between a submission and an assignment it covers."""

    __tablename__ = "submission_item"
    __table_args__ = (sa.UniqueConstraint("submission_id", "assignment_id"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    submission_id: uuid.UUID = Field(
        foreign_key="submission.id", index=True, ondelete="CASCADE"
    )
    assignment_id: uuid.UUID = Field(
        foreign_key="assignment.id", index=True, ondelete="CASCADE"
    )


class Verdict(Base, table=True):
    """An AI or parent judgement of an assignment."""

    __tablename__ = "verdict"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    assignment_id: uuid.UUID = Field(
        foreign_key="assignment.id", index=True, ondelete="CASCADE"
    )
    submission_id: uuid.UUID | None = Field(
        default=None, foreign_key="submission.id", index=True, ondelete="SET NULL"
    )
    source: VerdictSource = Field(
        sa_column=sa.Column(pg_enum(VerdictSource, "verdict_source"), nullable=False)
    )
    result: VerdictResult = Field(
        sa_column=sa.Column(pg_enum(VerdictResult, "verdict_result"), nullable=False)
    )
    grade: ParentGrade | None = Field(
        default=None,
        sa_column=sa.Column(pg_enum(ParentGrade, "parent_grade"), nullable=True),
    )
    confidence: float | None = Field(default=None)
    is_final: bool = Field(
        default=False, sa_column_kwargs={"server_default": sa.false()}
    )
    created_by: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL"
    )
    comment: str | None = Field(default=None, sa_column=sa.Column(sa.Text()))
    details: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=sa.Column(JSONB, nullable=False, server_default=sa.text("'{}'")),
    )

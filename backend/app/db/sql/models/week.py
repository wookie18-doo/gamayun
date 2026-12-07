import uuid
from datetime import date, datetime

import sqlalchemy as sa
from sqlmodel import Field

from app.db.sql.base import Base
from app.db.sql.models.enums import AssignmentStatus, WeekStatus, pg_enum


class Week(Base, table=True):
    """A child's study week with its approval and sending times."""

    __tablename__ = "week"
    __table_args__ = (
        sa.UniqueConstraint("child_id", "starts_on"),
        sa.Index("ix_week_status_send_at", "status", "send_at"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    family_id: uuid.UUID = Field(
        foreign_key="family.id", index=True, ondelete="CASCADE"
    )
    child_id: uuid.UUID = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    starts_on: date
    status: WeekStatus = Field(
        default=WeekStatus.DRAFT,
        sa_column=sa.Column(
            pg_enum(WeekStatus, "week_status"),
            nullable=False,
            server_default=WeekStatus.DRAFT.value,
        ),
    )
    approved_by: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL"
    )
    approved_at: datetime | None = Field(
        default=None, sa_column=sa.Column(sa.DateTime(timezone=True), nullable=True)
    )
    send_at: datetime | None = Field(
        default=None, sa_column=sa.Column(sa.DateTime(timezone=True), nullable=True)
    )
    sent_at: datetime | None = Field(
        default=None, sa_column=sa.Column(sa.DateTime(timezone=True), nullable=True)
    )
    closed_at: datetime | None = Field(
        default=None, sa_column=sa.Column(sa.DateTime(timezone=True), nullable=True)
    )


class Assignment(Base, table=True):
    """One exercise placed into a child's week."""

    __tablename__ = "assignment"
    __table_args__ = (
        sa.UniqueConstraint("week_id", "exercise_id"),
        sa.Index("ix_assignment_child_id_status", "child_id", "status"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    week_id: uuid.UUID = Field(foreign_key="week.id", index=True, ondelete="CASCADE")
    child_id: uuid.UUID = Field(foreign_key="user.id", ondelete="CASCADE")
    exercise_id: uuid.UUID = Field(
        foreign_key="exercise.id", index=True, ondelete="CASCADE"
    )
    subject_id: int = Field(foreign_key="subject.id")
    task_type_id: int = Field(foreign_key="task_type.id")
    position: int = Field(default=0)
    status: AssignmentStatus = Field(
        default=AssignmentStatus.DRAFT,
        sa_column=sa.Column(
            pg_enum(AssignmentStatus, "assignment_status"),
            nullable=False,
            server_default=AssignmentStatus.DRAFT.value,
        ),
    )
    carried_from_id: uuid.UUID | None = Field(
        default=None, foreign_key="assignment.id", ondelete="SET NULL"
    )
    locked: bool = Field(default=False, sa_column_kwargs={"server_default": sa.false()})

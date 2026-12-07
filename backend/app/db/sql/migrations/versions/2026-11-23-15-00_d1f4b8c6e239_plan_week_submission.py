"""Plan, week, assignment, submission, verdict and skill level tables.

Revision ID: d1f4b8c6e239
Revises: c9e3a7b5d128
Create Date: 2026-11-23 15:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "d1f4b8c6e239"
down_revision = "c9e3a7b5d128"
branch_labels = None
depends_on = None

_GRADES = ("preschool", *(f"g{n}" for n in range(1, 12)))
_LANGUAGES = ("ru", "sl", "en")
_NEW_ENUMS = {
    "week_status": ("draft", "scheduled", "sent", "closed"),
    "assignment_status": (
        "draft",
        "approved",
        "issued",
        "submitted",
        "awaiting_parent",
        "done",
        "not_done",
        "carried_over",
    ),
    "verdict_source": ("ai", "parent"),
    "verdict_result": (
        "correct",
        "incorrect",
        "unreadable",
        "needs_parent",
        "done",
        "not_done",
    ),
    "parent_grade": ("excellent", "good", "again"),
}


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    ]


def _enum(name: str, **kwargs: object) -> postgresql.ENUM:
    if name == "grade":
        values = _GRADES
    elif name == "language":
        values = _LANGUAGES
    elif name == "submission_kind":
        values = ("photo", "voice")
    else:
        values = _NEW_ENUMS[name]
    return postgresql.ENUM(*values, name=name, create_type=False, **kwargs)


def upgrade() -> None:
    """Run the migration."""
    bind = op.get_bind()
    for name in _NEW_ENUMS:
        _enum(name).create(bind, checkfirst=True)

    op.create_table(
        "plan_share",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("child_id", sa.Uuid(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("task_type_id", sa.Integer(), nullable=True),
        sa.Column("percent", sa.Integer(), nullable=False),
        sa.Column("grade", _enum("grade"), nullable=True),
        sa.Column("olympiad_percent", sa.Integer(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["child_id"], ["user.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subject_id"], ["subject.id"]),
        sa.ForeignKeyConstraint(["task_type_id"], ["task_type.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("child_id", "subject_id", "task_type_id"),
    )
    op.create_index(op.f("ix_plan_share_child_id"), "plan_share", ["child_id"])
    op.create_index(
        "uq_plan_share_child_subject_no_type",
        "plan_share",
        ["child_id", "subject_id"],
        unique=True,
        postgresql_where=sa.text("task_type_id IS NULL"),
    )
    op.create_table(
        "plan_language",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("child_id", sa.Uuid(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("language", _enum("language"), nullable=False),
        sa.Column("percent", sa.Integer(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["child_id"], ["user.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subject_id"], ["subject.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("child_id", "subject_id", "language"),
    )
    op.create_index(op.f("ix_plan_language_child_id"), "plan_language", ["child_id"])
    op.create_table(
        "plan_book_exclusion",
        sa.Column("child_id", sa.Uuid(), nullable=False),
        sa.Column("book_id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["child_id"], ["user.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["book_id"], ["book.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("child_id", "book_id"),
    )

    op.create_table(
        "week",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("child_id", sa.Uuid(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column(
            "status", _enum("week_status"), server_default="draft", nullable=False
        ),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("send_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["family_id"], ["family.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["child_id"], ["user.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["approved_by"], ["user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("child_id", "starts_on"),
    )
    op.create_index(op.f("ix_week_family_id"), "week", ["family_id"])
    op.create_index(op.f("ix_week_child_id"), "week", ["child_id"])
    op.create_index("ix_week_status_send_at", "week", ["status", "send_at"])
    op.create_table(
        "assignment",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("week_id", sa.Uuid(), nullable=False),
        sa.Column("child_id", sa.Uuid(), nullable=False),
        sa.Column("exercise_id", sa.Uuid(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("task_type_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            _enum("assignment_status"),
            server_default="draft",
            nullable=False,
        ),
        sa.Column("carried_from_id", sa.Uuid(), nullable=True),
        sa.Column("locked", sa.Boolean(), server_default=sa.false(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["week_id"], ["week.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["child_id"], ["user.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["exercise_id"], ["exercise.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subject_id"], ["subject.id"]),
        sa.ForeignKeyConstraint(["task_type_id"], ["task_type.id"]),
        sa.ForeignKeyConstraint(
            ["carried_from_id"], ["assignment.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("week_id", "exercise_id"),
    )
    op.create_index(op.f("ix_assignment_week_id"), "assignment", ["week_id"])
    op.create_index(op.f("ix_assignment_exercise_id"), "assignment", ["exercise_id"])
    op.create_index(
        "ix_assignment_child_id_status", "assignment", ["child_id", "status"]
    )

    op.create_table(
        "submission",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("child_id", sa.Uuid(), nullable=False),
        sa.Column("kind", _enum("submission_kind"), nullable=False),
        sa.Column("tg_message_id", sa.BigInteger(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["family_id"], ["family.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["child_id"], ["user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_submission_family_id"), "submission", ["family_id"])
    op.create_index(op.f("ix_submission_child_id"), "submission", ["child_id"])
    op.create_table(
        "submission_file",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("mime", sa.String(length=100), nullable=False),
        sa.Column("tg_file_unique_id", sa.String(length=100), nullable=True),
        sa.Column("transcript", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["submission_id"], ["submission.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_submission_file_submission_id"), "submission_file", ["submission_id"]
    )
    op.create_table(
        "submission_item",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False),
        sa.Column("assignment_id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["submission_id"], ["submission.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["assignment_id"], ["assignment.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("submission_id", "assignment_id"),
    )
    op.create_index(
        op.f("ix_submission_item_submission_id"), "submission_item", ["submission_id"]
    )
    op.create_index(
        op.f("ix_submission_item_assignment_id"), "submission_item", ["assignment_id"]
    )
    op.create_table(
        "verdict",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("assignment_id", sa.Uuid(), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=True),
        sa.Column("source", _enum("verdict_source"), nullable=False),
        sa.Column("result", _enum("verdict_result"), nullable=False),
        sa.Column("grade", _enum("parent_grade"), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("is_final", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column(
            "details",
            postgresql.JSONB(),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["assignment_id"], ["assignment.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"], ["submission.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["created_by"], ["user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_verdict_assignment_id"), "verdict", ["assignment_id"])
    op.create_index(op.f("ix_verdict_submission_id"), "verdict", ["submission_id"])
    op.create_table(
        "skill_level",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("child_id", sa.Uuid(), nullable=False),
        sa.Column("topic_id", sa.Integer(), nullable=False),
        sa.Column("level", sa.Integer(), server_default="1", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("correct", sa.Integer(), server_default="0", nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["child_id"], ["user.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["topic_id"], ["topic.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("child_id", "topic_id"),
    )
    op.create_index(op.f("ix_skill_level_child_id"), "skill_level", ["child_id"])


def downgrade() -> None:
    """Undo the migration."""
    for table in (
        "skill_level",
        "verdict",
        "submission_item",
        "submission_file",
        "submission",
        "assignment",
        "week",
        "plan_book_exclusion",
        "plan_language",
        "plan_share",
    ):
        op.drop_table(table)
    for name in _NEW_ENUMS:
        op.execute(f"DROP TYPE IF EXISTS {name}")

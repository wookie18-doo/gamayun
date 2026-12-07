"""Lexicon of word forms for spelling tasks.

Revision ID: e1a5c9d7f340
Revises: d1f4b8c6e239
Create Date: 2026-11-23 16:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "e1a5c9d7f340"
down_revision = "d1f4b8c6e239"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Run the migration."""
    op.create_table(
        "lexicon_form",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "language",
            postgresql.ENUM("ru", "sl", "en", name="language", create_type=False),
            nullable=False,
        ),
        sa.Column("form", sa.String(length=100), nullable=False),
        sa.Column("lemma", sa.String(length=100), nullable=False),
        sa.Column("pos", sa.String(length=20), nullable=True),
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
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_lexicon_form_language_form", "lexicon_form", ["language", "form"]
    )
    op.create_index(
        "ix_lexicon_form_language_lemma", "lexicon_form", ["language", "lemma"]
    )


def downgrade() -> None:
    """Revert the migration."""
    op.drop_index("ix_lexicon_form_language_lemma", table_name="lexicon_form")
    op.drop_index("ix_lexicon_form_language_form", table_name="lexicon_form")
    op.drop_table("lexicon_form")

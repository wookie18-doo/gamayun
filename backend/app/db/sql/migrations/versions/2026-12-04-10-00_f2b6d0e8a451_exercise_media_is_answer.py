"""Mark exercise pictures that are the answer.

Revision ID: f2b6d0e8a451
Revises: e1a5c9d7f340
Create Date: 2026-12-04 10:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "f2b6d0e8a451"
down_revision = "e1a5c9d7f340"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Run the migration."""
    op.add_column(
        "exercise_media",
        sa.Column(
            "is_answer", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
    )


def downgrade() -> None:
    """Revert the migration."""
    op.drop_column("exercise_media", "is_answer")

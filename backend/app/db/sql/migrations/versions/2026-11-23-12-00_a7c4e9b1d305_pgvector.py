"""Enable pgvector extension.

Revision ID: a7c4e9b1d305
Revises: f3a9c1d2e4b6
Create Date: 2026-11-23 12:00:00.000000

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "a7c4e9b1d305"
down_revision = "f3a9c1d2e4b6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Run the migration."""
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade() -> None:
    """Undo the migration."""
    op.execute("DROP EXTENSION IF EXISTS vector")

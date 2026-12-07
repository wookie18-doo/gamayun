"""Family, account columns, role and permission seeds.

Revision ID: b8d2f6a4c917
Revises: a7c4e9b1d305
Create Date: 2026-11-23 13:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "b8d2f6a4c917"
down_revision = "a7c4e9b1d305"
branch_labels = None
depends_on = None

_PARENT_PERMISSIONS = (
    "invite:child",
    "child:manage",
    "week:edit",
    "week:approve",
    "review:verdict",
    "content:manage",
    "progress:view",
)
_ROLE_PERMISSIONS = {
    "owner": (
        "family:manage",
        "member:manage",
        "invite:parent",
        *_PARENT_PERMISSIONS,
    ),
    "parent": _PARENT_PERMISSIONS,
    "child": ("progress:view", "assignment:view_own", "submission:create_own"),
}
_GRADES = ("preschool", *(f"g{n}" for n in range(1, 12)))
_LANGUAGES = ("ru", "sl", "en")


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


def _seed_roles() -> None:
    bind = op.get_bind()
    permission_names = sorted(
        {name for names in _ROLE_PERMISSIONS.values() for name in names}
    )
    for name in permission_names:
        bind.execute(
            sa.text(
                "INSERT INTO permission (name) VALUES (:name) "
                "ON CONFLICT (name) DO NOTHING"
            ),
            {"name": name},
        )
    for role, names in _ROLE_PERMISSIONS.items():
        bind.execute(
            sa.text(
                "INSERT INTO role (name) VALUES (:name) ON CONFLICT (name) DO NOTHING"
            ),
            {"name": role},
        )
        for name in names:
            bind.execute(
                sa.text(
                    "INSERT INTO role_permission (role_id, permission_id) "
                    "SELECT r.id, p.id FROM role r, permission p "
                    "WHERE r.name = :role AND p.name = :perm "
                    "ON CONFLICT DO NOTHING"
                ),
                {"role": role, "perm": name},
            )


def _backfill_existing_users() -> None:
    # Each pre-existing user becomes the owner of a family sharing their id.
    op.execute(
        "INSERT INTO family (id, name, timezone) "
        "SELECT id, split_part(email, '@', 1), 'UTC' FROM \"user\""
    )
    op.execute(
        'UPDATE "user" SET family_id = id, '
        "role_id = (SELECT id FROM role WHERE name = 'owner'), "
        "first_name = COALESCE(first_name, split_part(email, '@', 1)), "
        "last_name = COALESCE(last_name, ''), "
        "username = COALESCE(username, 'user_' || replace(id::text, '-', ''))"
    )


def upgrade() -> None:
    """Run the migration."""
    op.create_table(
        "family",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
    )
    _seed_roles()

    op.add_column("user", sa.Column("family_id", sa.Uuid(), nullable=True))
    op.add_column("user", sa.Column("role_id", sa.Integer(), nullable=True))
    op.add_column("user", sa.Column("telegram_id", sa.BigInteger(), nullable=True))
    op.add_column(
        "user",
        sa.Column(
            "timezone", sa.String(length=64), server_default="UTC", nullable=False
        ),
    )
    op.add_column(
        "user",
        sa.Column("locale", sa.String(length=16), server_default="ru", nullable=False),
    )
    op.add_column(
        "user",
        sa.Column(
            "notify_submissions",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
    )
    op.add_column(
        "user",
        sa.Column(
            "notify_weekly", sa.Boolean(), server_default=sa.true(), nullable=False
        ),
    )
    _backfill_existing_users()
    op.alter_column("user", "family_id", nullable=False)
    op.alter_column("user", "role_id", nullable=False)
    op.alter_column(
        "user", "username", existing_type=sa.String(length=150), nullable=False
    )
    op.alter_column(
        "user", "first_name", existing_type=sa.String(length=150), nullable=False
    )
    op.alter_column(
        "user", "last_name", existing_type=sa.String(length=150), nullable=False
    )
    op.create_foreign_key("fk_user_family_id", "user", "family", ["family_id"], ["id"])
    op.create_foreign_key("fk_user_role_id", "user", "role", ["role_id"], ["id"])
    op.create_index(op.f("ix_user_family_id"), "user", ["family_id"], unique=False)
    op.create_index(op.f("ix_user_telegram_id"), "user", ["telegram_id"], unique=True)

    op.create_table(
        "child_profile",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("grade", sa.Enum(*_GRADES, name="grade"), nullable=False),
        sa.Column(
            "language",
            sa.Enum(*_LANGUAGES, name="language"),
            server_default="ru",
            nullable=False,
        ),
        sa.Column("weekly_total", sa.Integer(), nullable=False),
        sa.Column("draft_weekday", sa.Integer(), nullable=False),
        sa.Column("draft_time", sa.Time(), nullable=False),
        sa.Column("send_weekday", sa.Integer(), nullable=False),
        sa.Column("send_time", sa.Time(), nullable=False),
        sa.Column("use_generated", sa.Boolean(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
        sa.PrimaryKeyConstraint("user_id"),
    )

    op.create_table(
        "child_reminder",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("child_id", sa.Uuid(), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("time", sa.Time(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["child_id"], ["user.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("child_id", "weekday", "time"),
    )
    op.create_index(
        op.f("ix_child_reminder_child_id"), "child_reminder", ["child_id"]
    )

    op.create_table(
        "invite",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("target_user_id", sa.Uuid(), nullable=True),
        sa.Column("code_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_by", sa.Uuid(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["family_id"], ["family.id"]),
        sa.ForeignKeyConstraint(["role_id"], ["role.id"]),
        sa.ForeignKeyConstraint(["target_user_id"], ["user.id"]),
        sa.ForeignKeyConstraint(["used_by"], ["user.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["user.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_invite_family_id"), "invite", ["family_id"])
    op.create_index(op.f("ix_invite_code_hash"), "invite", ["code_hash"], unique=True)


def downgrade() -> None:
    """Undo the migration."""
    op.drop_table("invite")
    op.drop_table("child_reminder")
    op.drop_table("child_profile")
    op.execute("DROP TYPE IF EXISTS language")
    op.execute("DROP TYPE IF EXISTS grade")
    op.drop_index(op.f("ix_user_telegram_id"), table_name="user")
    op.drop_index(op.f("ix_user_family_id"), table_name="user")
    op.drop_constraint("fk_user_role_id", "user", type_="foreignkey")
    op.drop_constraint("fk_user_family_id", "user", type_="foreignkey")
    op.alter_column(
        "user", "last_name", existing_type=sa.String(length=150), nullable=True
    )
    op.alter_column(
        "user", "first_name", existing_type=sa.String(length=150), nullable=True
    )
    op.alter_column(
        "user", "username", existing_type=sa.String(length=150), nullable=True
    )
    for column in (
        "notify_weekly",
        "notify_submissions",
        "locale",
        "timezone",
        "telegram_id",
        "role_id",
        "family_id",
    ):
        op.drop_column("user", column)
    op.execute(
        "DELETE FROM user_role WHERE role_id IN "
        "(SELECT id FROM role WHERE name IN ('owner', 'parent', 'child'))"
    )
    op.execute(
        "DELETE FROM role_permission WHERE role_id IN "
        "(SELECT id FROM role WHERE name IN ('owner', 'parent', 'child'))"
    )
    op.execute("DELETE FROM role WHERE name IN ('owner', 'parent', 'child')")
    op.drop_table("family")

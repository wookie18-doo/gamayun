import importlib.util
import uuid
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.sql.models.family import Family
from app.db.sql.models.role_based import Permission, Role, RolePermission
from app.db.sql.models.users import User
from app.db.sql.seed import ROLE_PERMISSIONS
from app.services.permissions import Perm
from app.services.permissions import Role as RoleCode

_PARENT = {
    Perm.INVITE_CHILD,
    Perm.CHILD_MANAGE,
    Perm.WEEK_EDIT,
    Perm.WEEK_APPROVE,
    Perm.REVIEW_VERDICT,
    Perm.CONTENT_MANAGE,
    Perm.PROGRESS_VIEW,
}
_MATRIX = {
    RoleCode.OWNER: _PARENT
    | {Perm.FAMILY_MANAGE, Perm.MEMBER_MANAGE, Perm.INVITE_PARENT},
    RoleCode.PARENT: _PARENT,
    RoleCode.CHILD: {
        Perm.PROGRESS_VIEW,
        Perm.ASSIGNMENT_VIEW_OWN,
        Perm.SUBMISSION_CREATE_OWN,
    },
}


async def _role_permissions(session: AsyncSession, role: str) -> set[str]:
    role_id = (await session.exec(select(Role.id).where(Role.name == role))).one()
    permission_ids = (
        await session.exec(
            select(RolePermission.permission_id).where(
                RolePermission.role_id == role_id
            )
        )
    ).all()
    names = await session.exec(
        select(Permission.name).where(col(Permission.id).in_(permission_ids))
    )
    return set(names.all())


async def _make_family(session: AsyncSession) -> Family:
    family = Family(**{"name": "Test", "timezone": "UTC"})
    session.add(family)
    await session.flush()
    return family


async def _owner_role_id(session: AsyncSession) -> int:
    result = await session.exec(select(Role.id).where(Role.name == "owner"))
    role_id = result.one()
    assert role_id is not None
    return role_id


def _user(**overrides: Any) -> User:
    suffix = uuid.uuid4().hex
    values: dict[str, Any] = {
        "email": f"{suffix}@example.com",
        "hashed_password": "x",
        "username": suffix,
        "first_name": "A",
        "last_name": "B",
    }
    values.update(overrides)
    return User(**values)


async def test_seeded_roles_have_exactly_matrix_permissions(
    dbsession: AsyncSession,
) -> None:
    """Each seeded role holds exactly the permissions of the spec matrix."""
    for role, expected in _MATRIX.items():
        assert await _role_permissions(dbsession, role) == {str(p) for p in expected}


async def test_all_permission_codes_are_seeded(dbsession: AsyncSession) -> None:
    """Every Perm code exists as a permission row."""
    result = await dbsession.exec(select(Permission.name))
    assert set(result.all()) >= {str(p) for p in Perm}


async def test_user_without_family_fails(dbsession: AsyncSession) -> None:
    """A user with no family_id cannot be inserted."""
    role_id = await _owner_role_id(dbsession)
    dbsession.add(_user(role_id=role_id))
    with pytest.raises(IntegrityError):
        await dbsession.flush()


async def test_user_without_role_fails(dbsession: AsyncSession) -> None:
    """A user with no role_id cannot be inserted."""
    family = await _make_family(dbsession)
    dbsession.add(_user(family_id=family.id))
    with pytest.raises(IntegrityError):
        await dbsession.flush()


async def test_telegram_id_is_unique(dbsession: AsyncSession) -> None:
    """Two users cannot share a telegram_id."""
    family = await _make_family(dbsession)
    role_id = await _owner_role_id(dbsession)
    tg_id = 9_000_000_001
    dbsession.add(_user(family_id=family.id, role_id=role_id, telegram_id=tg_id))
    await dbsession.flush()
    dbsession.add(_user(family_id=family.id, role_id=role_id, telegram_id=tg_id))
    with pytest.raises(IntegrityError):
        await dbsession.flush()


async def test_null_telegram_id_is_not_unique(dbsession: AsyncSession) -> None:
    """Several users may have no telegram_id."""
    family = await _make_family(dbsession)
    role_id = await _owner_role_id(dbsession)
    dbsession.add(_user(family_id=family.id, role_id=role_id))
    dbsession.add(_user(family_id=family.id, role_id=role_id))
    await dbsession.flush()


async def test_user_defaults(dbsession: AsyncSession) -> None:
    """New account columns get their defaults."""
    family = await _make_family(dbsession)
    role_id = await _owner_role_id(dbsession)
    user = _user(family_id=family.id, role_id=role_id)
    dbsession.add(user)
    await dbsession.flush()
    await dbsession.refresh(user)
    assert (user.timezone, user.locale) == ("UTC", "ru")
    assert user.notify_submissions is True
    assert user.notify_weekly is True
    assert user.telegram_id is None


def test_migration_seed_matches_seed_module_and_perm() -> None:
    """The frozen migration matrix equals seed.py and covers every Perm."""
    path = (
        Path(__file__).resolve().parents[2]
        / "app/db/sql/migrations/versions"
        / "2026-11-23-13-00_b8d2f6a4c917_accounts.py"
    )
    spec = importlib.util.spec_from_file_location("accounts_migration", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    migration = {role: set(names) for role, names in module._ROLE_PERMISSIONS.items()}
    assert migration == {role: set(n) for role, n in ROLE_PERMISSIONS.items()}
    union = {name for names in migration.values() for name in names}
    assert union == {p.value for p in Perm}

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from datetime import time as dt_time
from typing import Any

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.sql.models.enums import Grade
from app.db.sql.models.family import ChildProfile, ChildReminder, Family, Invite
from app.db.sql.models.role_based import Role, UserPermission
from app.db.sql.models.users import User
from app.services.actor import Actor
from app.services.permissions import Role as RoleCode


@dataclass
class FamilyFixture:
    """A family with one member per role."""

    family: Family
    owner: User
    parent: User
    child: User

    def by_role(self, role: RoleCode) -> User:
        """
        Pick the member holding a role.

        :param role: role code.
        :return: the member.
        """
        return {
            RoleCode.OWNER: self.owner,
            RoleCode.PARENT: self.parent,
            RoleCode.CHILD: self.child,
        }[role]


async def make_user(
    session: AsyncSession, family_id: uuid.UUID, role: RoleCode, **overrides: Any
) -> User:
    """
    Insert a user with the given primary role.

    :param session: session to write with.
    :param family_id: family of the user.
    :param role: primary role code.
    :param overrides: extra user fields.
    :return: the flushed user.
    """
    role_id = (await session.exec(select(Role.id).where(Role.name == role))).one()
    suffix = uuid.uuid4().hex
    values: dict[str, Any] = {
        "email": f"{suffix}@example.com",
        "hashed_password": "x",
        "username": suffix,
        "first_name": "A",
        "last_name": "B",
        "family_id": family_id,
        "role_id": role_id,
    }
    values.update(overrides)
    user = User(**values)
    session.add(user)
    await session.flush()
    return user


async def make_family(session: AsyncSession) -> FamilyFixture:
    """
    Insert a family with an owner, a parent and a child.

    :param session: session to write with.
    :return: the created family and members.
    """
    # kwargs dict: mypy demands server-default created_at otherwise
    family = Family(**{"name": "Test", "timezone": "UTC"})  # noqa: PIE804
    session.add(family)
    await session.flush()
    return FamilyFixture(
        family=family,
        owner=await make_user(session, family.id, RoleCode.OWNER),
        parent=await make_user(session, family.id, RoleCode.PARENT),
        child=await make_user(session, family.id, RoleCode.CHILD),
    )


def actor_for(user: User) -> Actor:
    """
    Build an API actor for a user.

    :param user: the acting user.
    :return: actor carrying the user's family.
    """
    return Actor(user_id=user.id, family_id=user.family_id, via="api")


def make_child_profile(user_id: uuid.UUID, **overrides: Any) -> ChildProfile:
    """
    Build a child profile.

    :param user_id: child user id.
    :param overrides: extra profile fields.
    :return: unsaved profile.
    """
    values: dict[str, Any] = {"user_id": user_id, "grade": Grade.G1}
    values.update(overrides)
    return ChildProfile(**values)


def make_invite(
    family_id: uuid.UUID, role_id: int, created_by: uuid.UUID, **overrides: Any
) -> Invite:
    """
    Build an invite valid for 72 hours.

    :param family_id: family of the invite.
    :param role_id: role granted by the invite.
    :param created_by: creator user id.
    :param overrides: extra invite fields.
    :return: unsaved invite.
    """
    values: dict[str, Any] = {
        "family_id": family_id,
        "role_id": role_id,
        "created_by": created_by,
        "code_hash": uuid.uuid4().hex * 2,
        "expires_at": datetime.now(UTC) + timedelta(hours=72),
    }
    values.update(overrides)
    return Invite(**values)


def make_child_reminder(child_id: uuid.UUID, **overrides: Any) -> ChildReminder:
    """
    Build a Monday 18:00 reminder.

    :param child_id: child user id.
    :param overrides: extra reminder fields.
    :return: unsaved reminder.
    """
    values: dict[str, Any] = {
        "child_id": child_id,
        "weekday": 0,
        "time": dt_time(18, 0),
    }
    values.update(overrides)
    return ChildReminder(**values)


def make_user_permission(user_id: uuid.UUID, permission_id: int) -> UserPermission:
    """
    Build a direct user permission grant.

    :param user_id: user id.
    :param permission_id: permission id.
    :return: unsaved grant.
    """
    values: dict[str, Any] = {"user_id": user_id, "permission_id": permission_id}
    return UserPermission(**values)

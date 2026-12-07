"""
Router in front of the concrete user DAO.

``UserQuery`` inherits directly from the concrete ``UserDAO`` for the SQL
backend (``app.dal.sql.user_dao.UserDAO``) -- so every
generic ``create``/``get``/``retrieve``/``update``/``delete`` operation is
already available on it as an inherited method, and it only adds the
domain-specific lookups ``UserService`` needs on top of them.
``UserService`` is written entirely against this class and builds it itself
from a db session/connection -- swapping backends means swapping which
``UserDAO`` it inherits from, not touching ``UserService``.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlmodel import col, select

from app.dal.sql.user_dao import UserDAO
from app.db.sql.models.enums import Grade
from app.db.sql.models.family import ChildProfile, Family
from app.db.sql.models.role_based import Role
from app.db.sql.models.users import User


class UserQuery(UserDAO):
    """Everything ``UserService`` needs to read and write user data."""

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        """
        Fetch a user by primary key.

        :param user_id: user id.
        :return: the user, or ``None`` if it doesn't exist.
        """
        return await self.get(user_id)

    async def get_by_email(self, email: str) -> User | None:
        """
        Fetch a user by email.

        :param email: user email.
        :return: the user, or ``None`` if it doesn't exist.
        """
        matches = await self.retrieve(limit=1, email=email)
        return matches[0] if matches else None

    async def update_password(self, user: User, hashed_password: str) -> None:
        """
        Overwrite a user's stored password hash.

        :param user: user to update.
        :param hashed_password: already-hashed new password.
        """
        await self.update(user.id, hashed_password=hashed_password)

    async def mark_verified(self, user: User) -> None:
        """
        Flag a user's email as verified.

        :param user: user to update.
        """
        await self.update(user.id, is_verified=True)

    async def set_otp(self, user: User, otp_hash: str, expires_at: datetime) -> None:
        """
        Store a one-time-password hash and its expiry for a user.

        Overwrites any previously pending OTP.

        :param user: user to update.
        :param otp_hash: hash of the OTP code, not the code itself.
        :param expires_at: when the OTP stops being valid.
        """
        await self.update(user.id, otp_hash=otp_hash, otp_expires_at=expires_at)

    async def get_otp(self, user: User) -> tuple[str, datetime] | None:
        """
        Fetch the pending OTP hash and expiry for a user, if any.

        :param user: user to look up.
        :return: ``(otp_hash, expires_at)``, or ``None`` if there's no
            pending OTP.
        """
        if user.otp_hash is None or user.otp_expires_at is None:
            return None
        return user.otp_hash, user.otp_expires_at

    async def clear_otp(self, user: User) -> None:
        """
        Remove a user's pending OTP, if any.

        :param user: user to update.
        """
        await self.update(user.id, otp_hash=None, otp_expires_at=None)

    async def create_family(self, name: str, timezone: str = "UTC") -> Family:
        """
        Create a family.

        :param name: family name.
        :param timezone: family timezone.
        :return: the created family.
        """
        family = Family(name=name, timezone=timezone)
        self.session.add(family)
        await self.session.flush()
        return family

    async def get_role_id(self, role_name: str) -> int:
        """
        Resolve a seeded role code to its id.

        :param role_name: role code, e.g. ``owner``.
        :return: the role id.
        """
        result = await self.session.exec(select(Role.id).where(Role.name == role_name))
        role_id = result.one()
        if role_id is None:
            raise RuntimeError(role_name)
        return role_id

    async def taken_usernames(self, base: str) -> set[str]:
        """
        List usernames equal to ``base`` or starting with ``base_``.

        :param base: username without a numeric suffix.
        :return: the matching usernames.
        """
        result = await self.session.exec(
            select(User.username).where(
                (User.username == base)
                | col(User.username).startswith(f"{base}_", autoescape=True)
            )
        )
        return set(result.all())

    async def create_child_profile(self, user_id: uuid.UUID, grade: Grade) -> None:
        """
        Create the study profile of a child with default settings.

        :param user_id: child user id.
        :param grade: school grade.
        """
        values: dict[str, Any] = {"user_id": user_id, "grade": grade}
        self.session.add(ChildProfile(**values))
        await self.session.flush()

    async def get_role_name(self, role_id: int) -> str:
        """
        Resolve a role id to its code.

        :param role_id: role id.
        :return: the role code, e.g. ``owner``.
        """
        result = await self.session.exec(select(Role.name).where(Role.id == role_id))
        return result.one()

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        """
        Fetch the user bound to a Telegram account.

        :param telegram_id: Telegram user id.
        :return: the user, or ``None`` if the account is not bound.
        """
        matches = await self.retrieve(limit=1, telegram_id=telegram_id)
        return matches[0] if matches else None

import uuid
from datetime import datetime

from sqlalchemy import delete
from sqlmodel import col, select

from app.dal.sql.base_query import BaseQuery
from app.db.sql.models.family import Invite
from app.db.sql.models.role_based import Role


class InviteDAO(BaseQuery[Invite]):
    """SQL queries for invites, via SQLModel."""

    _model = Invite

    async def get_by_hash_for_update(self, code_hash: str) -> Invite | None:
        """
        Fetch an invite by code hash and lock its row until commit.

        :param code_hash: keyed hash of the normalized code.
        :return: the invite, or ``None`` if there is none.
        """
        result = await self.session.exec(
            select(Invite)
            .where(Invite.code_hash == code_hash)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return result.first()

    async def get_for_update(self, invite_id: uuid.UUID) -> Invite | None:
        """
        Fetch an invite by id and lock its row until commit.

        :param invite_id: invite id.
        :return: the invite, or ``None`` if there is none.
        """
        result = await self.session.exec(
            select(Invite)
            .where(Invite.id == invite_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return result.first()

    async def hash_exists(self, code_hash: str) -> bool:
        """
        Check whether an invite with this code hash exists.

        :param code_hash: keyed hash of the normalized code.
        :return: True if taken.
        """
        result = await self.session.exec(
            select(Invite.id).where(Invite.code_hash == code_hash)
        )
        return result.first() is not None

    async def list_with_roles(self, family_id: uuid.UUID) -> list[tuple[Invite, str]]:
        """
        Fetch every invite of a family with the code of its role.

        :param family_id: family to list.
        :return: ``(invite, role_name)`` pairs, newest first.
        """
        result = await self.session.exec(
            select(Invite, Role.name)
            .join(Role, col(Role.id) == col(Invite.role_id))
            .where(Invite.family_id == family_id)
            .order_by(col(Invite.expires_at).desc(), col(Invite.id))
        )
        return [(invite, role_name) for invite, role_name in result.all()]

    async def delete_unused_expired(self, now: datetime) -> int:
        """
        Delete invites that expired without being used.

        :param now: current time.
        :return: number of deleted rows.
        """
        result = await self.session.exec(
            delete(Invite)
            .where(col(Invite.used_at).is_(None), col(Invite.expires_at) < now)
            .returning(col(Invite.id))
        )
        return len(result.all())

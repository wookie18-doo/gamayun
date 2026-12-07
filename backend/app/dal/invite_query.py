"""
Router in front of the concrete invite DAO.

``InviteQuery`` inherits from ``app.dal.sql.invite_dao.InviteDAO`` and adds
the domain-level operations ``InviteService`` needs.
"""

import uuid
from datetime import datetime

from app.dal.sql.invite_dao import InviteDAO
from app.db.sql.models.family import Invite


class InviteQuery(InviteDAO):
    """Everything ``InviteService`` needs to read and write invites."""

    async def mark_used(
        self, invite: Invite, user_id: uuid.UUID, used_at: datetime
    ) -> None:
        """
        Consume an invite.

        :param invite: invite to consume.
        :param user_id: user who redeemed it.
        :param used_at: redemption time.
        """
        invite.used_at = used_at
        invite.used_by = user_id
        await self.session.flush()

    async def mark_revoked(self, invite: Invite, revoked_at: datetime) -> None:
        """
        Revoke an invite.

        :param invite: invite to revoke.
        :param revoked_at: revocation time.
        """
        invite.revoked_at = revoked_at
        await self.session.flush()

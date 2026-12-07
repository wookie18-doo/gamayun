"""
Router in front of the concrete family DAO.

``FamilyQuery`` inherits from ``app.dal.sql.family_dao.FamilyDAO`` and adds
the domain-level operations ``FamilyService`` needs. Every list lookup takes
``family_id``.
"""

import uuid

from app.dal.sql.family_dao import FamilyDAO
from app.db.sql.models.family import Family
from app.db.sql.models.users import User


class FamilyQuery(FamilyDAO):
    """Everything ``FamilyService`` needs to read and write family data."""

    async def get_family(self, family_id: uuid.UUID) -> Family | None:
        """
        Fetch a family by primary key.

        :param family_id: family id.
        :return: the family, or ``None`` if it doesn't exist.
        """
        return await self.get(family_id)

    async def update_family(
        self, family_id: uuid.UUID, name: str, timezone: str
    ) -> Family | None:
        """
        Overwrite family settings.

        :param family_id: family id.
        :param name: new name.
        :param timezone: new IANA timezone.
        :return: the updated family, or ``None`` if it doesn't exist.
        """
        return await self.update(family_id, name=name, timezone=timezone)

    async def update_user(
        self,
        user: User,
        role_id: int | None = None,
        is_active: bool | None = None,
    ) -> None:
        """
        Change role and/or activity flag of a user; ``None`` leaves a field.

        :param user: user to update.
        :param role_id: new primary role id.
        :param is_active: new activity flag.
        """
        if role_id is not None:
            user.role_id = role_id
        if is_active is not None:
            user.is_active = is_active
        await self.session.flush()

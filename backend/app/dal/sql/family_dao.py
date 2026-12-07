import uuid

from sqlalchemy import delete, func, update
from sqlmodel import col, select

from app.dal.sql.base_query import BaseQuery
from app.db.sql.models.family import ChildProfile, ChildReminder, Family, Invite
from app.db.sql.models.role_based import Role, UserPermission, UserRole
from app.db.sql.models.users import User


class FamilyDAO(BaseQuery[Family]):
    """SQL queries for the family and its members, via SQLModel."""

    _model = Family

    async def list_users_with_roles(
        self, family_id: uuid.UUID
    ) -> list[tuple[User, str]]:
        """
        Fetch every member of a family with their primary role code.

        :param family_id: family to list.
        :return: ``(user, role_name)`` pairs ordered by username.
        """
        result = await self.session.exec(
            select(User, Role.name)
            .join(Role, col(Role.id) == col(User.role_id))
            .where(User.family_id == family_id)
            .order_by(col(User.username))
        )
        return [(user, role_name) for user, role_name in result.all()]

    async def get_user_with_role(
        self, family_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[User, str] | None:
        """
        Fetch a member of a family with their primary role code.

        :param family_id: family the user must belong to.
        :param user_id: user id.
        :return: ``(user, role_name)``, or ``None`` if not in that family.
        """
        result = await self.session.exec(
            select(User, Role.name)
            .join(Role, col(Role.id) == col(User.role_id))
            .where(User.family_id == family_id, User.id == user_id)
        )
        row = result.first()
        return (row[0], row[1]) if row is not None else None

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

    async def count_active_owners(self, family_id: uuid.UUID) -> int:
        """
        Count active owners of a family.

        :param family_id: family to count in.
        :return: number of active users with the owner role.
        """
        result = await self.session.exec(
            select(func.count())
            .select_from(User)
            .join(Role, col(Role.id) == col(User.role_id))
            .where(
                User.family_id == family_id,
                Role.name == "owner",
                col(User.is_active).is_(True),
            )
        )
        return result.one()

    async def lock_family(self, family_id: uuid.UUID) -> None:
        """
        Lock the family row until the transaction ends.

        Serializes concurrent last-owner checks.

        :param family_id: family to lock.
        """
        await self.session.exec(
            select(Family.id).where(Family.id == family_id).with_for_update()
        )

    async def delete_user_with_data(self, user: User) -> None:
        """
        Delete a user together with the rows that reference them.

        :param user: user to delete.
        """
        await self.session.exec(
            delete(ChildReminder).where(col(ChildReminder.child_id) == user.id)
        )
        await self.session.exec(
            delete(ChildProfile).where(col(ChildProfile.user_id) == user.id)
        )
        await self.session.exec(
            delete(UserRole).where(col(UserRole.user_id) == user.id)
        )
        await self.session.exec(
            delete(UserPermission).where(col(UserPermission.user_id) == user.id)
        )
        await self.session.exec(
            delete(Invite).where(
                (col(Invite.created_by) == user.id)
                | (col(Invite.target_user_id) == user.id)
            )
        )
        await self.session.exec(
            update(Invite).where(col(Invite.used_by) == user.id).values(used_by=None)
        )
        await self.session.delete(user)
        await self.session.flush()

    async def delete_family_with_data(self, family_id: uuid.UUID) -> None:
        """
        Delete a family with its invites and members.

        :param family_id: family to delete.
        """
        await self.session.exec(
            delete(Invite).where(col(Invite.family_id) == family_id)
        )
        users = await self.session.exec(select(User).where(User.family_id == family_id))
        for user in users.all():
            await self.delete_user_with_data(user)
        await self.delete(family_id)

    async def list_child_profiles(
        self, family_id: uuid.UUID
    ) -> dict[uuid.UUID, ChildProfile]:
        """
        Fetch the study profiles of the children of a family.

        :param family_id: family to read.
        :return: ``{child_id: profile}``.
        """
        result = await self.session.exec(
            select(ChildProfile)
            .join(User, col(User.id) == col(ChildProfile.user_id))
            .where(User.family_id == family_id)
        )
        return {profile.user_id: profile for profile in result.all()}

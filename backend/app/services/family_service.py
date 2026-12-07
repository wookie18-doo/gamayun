import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.family_query import FamilyQuery
from app.db.sql.models.family import ChildProfile
from app.db.sql.models.users import User
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.dto.child import ChildProfileSummary
from app.services.dto.family import FamilyDTO, FamilyUserDTO
from app.services.errors import ConflictError, NotFoundError, ValidationError
from app.services.permissions import Perm, Role

_NAME_MAX = 200
_TIMEZONE_MAX = 64


class FamilyService:
    """
    Business logic for the family and its members.

    Builds its own :class:`~app.dal.family_query.FamilyQuery` and
    :class:`~app.services.access_service.AccessService` from the session.
    The family is always the actor's own; there is no family id argument.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.queries = FamilyQuery(session)
        self.access = AccessService(session)

    async def get(self, actor: Actor) -> FamilyDTO:
        """
        Return the actor's family; any member may read it.

        :param actor: who performs the action.
        :raises NotFoundError: if the actor has no family.
        :return: the family.
        """
        family_id = self._family_id(actor)
        await self.access.require_member(actor, family_id)
        family = await self.queries.get_family(family_id)
        if family is None:
            raise NotFoundError("family")
        return FamilyDTO.model_validate(family)

    async def update(
        self, actor: Actor, name: str | None = None, timezone: str | None = None
    ) -> FamilyDTO:
        """
        Change family settings; requires ``family:manage``.

        :param actor: who performs the action.
        :param name: new family name, or ``None`` to keep it.
        :param timezone: new IANA timezone, or ``None`` to keep it.
        :raises ValidationError: if the name is blank or timezone unknown.
        :return: the updated family.
        """
        family_id = self._family_id(actor)
        await self.access.require(actor, family_id, Perm.FAMILY_MANAGE)
        current = await self.queries.get_family(family_id)
        if current is None:
            raise NotFoundError("family")
        name = current.name if name is None else name.strip()
        timezone = current.timezone if timezone is None else timezone
        if not name:
            raise ValidationError("family name must not be empty")
        if len(name) > _NAME_MAX or len(timezone) > _TIMEZONE_MAX:
            raise ValidationError("name or timezone is too long")
        try:
            ZoneInfo(timezone)
        except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
            raise ValidationError(f"unknown timezone {timezone}") from exc
        family = await self.queries.update_family(family_id, name, timezone)
        if family is None:
            raise NotFoundError("family")
        return FamilyDTO.model_validate(family)

    async def list_users(self, actor: Actor) -> list[FamilyUserDTO]:
        """
        List family members; requires ``child:manage`` (owner, parent).

        :param actor: who performs the action.
        :return: members of the actor's family.
        """
        family_id = self._family_id(actor)
        await self.access.require(actor, family_id, Perm.CHILD_MANAGE)
        rows = await self.queries.list_users_with_roles(family_id)
        profiles = await self.queries.list_child_profiles(family_id)
        return [self._to_dto(user, role, profiles.get(user.id)) for user, role in rows]

    async def update_user(
        self,
        actor: Actor,
        user_id: uuid.UUID,
        role: Role | None = None,
        is_active: bool | None = None,
    ) -> FamilyUserDTO:
        """
        Change a member's role and/or activity; requires ``member:manage``.

        :param actor: who performs the action.
        :param user_id: member to change.
        :param role: new primary role, or ``None`` to keep it.
        :param is_active: new activity flag, or ``None`` to keep it.
        :raises NotFoundError: if the user is not in the actor's family.
        :raises ConflictError: if the change would leave no active owner.
        :return: the updated member.
        """
        family_id = self._family_id(actor)
        await self.access.require(actor, family_id, Perm.MEMBER_MANAGE)
        await self.queries.lock_family(family_id)
        user, current_role = await self._get_member(family_id, user_id)
        loses_ownership = (role is not None and role != Role.OWNER) or (
            is_active is False
        )
        if current_role == Role.OWNER and loses_ownership:
            await self._ensure_other_owner(family_id, user)
        role_id = await self.queries.get_role_id(role) if role is not None else None
        await self.queries.update_user(user, role_id=role_id, is_active=is_active)
        updated, updated_role = await self._get_member(family_id, user_id)
        profiles = await self.queries.list_child_profiles(family_id)
        return self._to_dto(updated, updated_role, profiles.get(user_id))

    async def remove_user(self, actor: Actor, user_id: uuid.UUID) -> None:
        """
        Delete a member with their data; requires ``member:manage``.

        :param actor: who performs the action.
        :param user_id: member to delete.
        :raises NotFoundError: if the user is not in the actor's family.
        :raises ConflictError: if the user is the last active owner.
        """
        family_id = self._family_id(actor)
        await self.access.require(actor, family_id, Perm.MEMBER_MANAGE)
        await self.queries.lock_family(family_id)
        user, role = await self._get_member(family_id, user_id)
        if role == Role.OWNER:
            await self._ensure_other_owner(family_id, user)
        await self.queries.delete_user_with_data(user)

    async def delete(self, actor: Actor) -> None:
        """
        Delete the actor's family with all members; requires ``family:manage``.

        :param actor: who performs the action.
        """
        family_id = self._family_id(actor)
        await self.access.require(actor, family_id, Perm.FAMILY_MANAGE)
        await self.queries.delete_family_with_data(family_id)

    @staticmethod
    def _family_id(actor: Actor) -> uuid.UUID:
        if actor.family_id is None:
            raise NotFoundError("family")
        return actor.family_id

    async def _get_member(
        self, family_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[User, str]:
        member = await self.queries.get_user_with_role(family_id, user_id)
        if member is None:
            raise NotFoundError("user")
        return member

    async def _ensure_other_owner(self, family_id: uuid.UUID, user: User) -> None:
        # An inactive owner is not counted, so removing one is always safe.
        if not user.is_active:
            return
        if await self.queries.count_active_owners(family_id) <= 1:
            raise ConflictError("family must keep at least one active owner")

    @staticmethod
    def _to_dto(
        user: User, role: str, profile: ChildProfile | None = None
    ) -> FamilyUserDTO:
        summary = (
            ChildProfileSummary(
                grade=profile.grade,
                language=profile.language,
                weekly_total=profile.weekly_total,
            )
            if profile is not None and role == Role.CHILD
            else None
        )
        return FamilyUserDTO(
            id=user.id,
            email=user.email,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
            role=role,
            is_active=user.is_active,
            telegram_linked=user.telegram_id is not None,
            profile=summary,
        )

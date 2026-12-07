import uuid

from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.user_query import UserQuery
from app.db.sql.models.users import User
from app.services.actor import Actor
from app.services.errors import NotFoundError, PermissionDenied
from app.services.permission_service import PermissionService
from app.services.permissions import Perm


class AccessService:
    """
    Answers "may this actor do that in this family?" for other services.

    Builds its own :class:`~app.dal.user_query.UserQuery` and
    :class:`~app.services.permission_service.PermissionService` from the
    session it's given.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserQuery(session)

    async def require(self, actor: Actor, family_id: uuid.UUID, perm: Perm) -> None:
        """
        Ensure the actor belongs to the family and holds the permission.

        :param actor: who performs the action; the system actor always passes.
        :param family_id: family that owns the object being accessed.
        :param perm: permission the action requires.
        :raises NotFoundError: if the object belongs to another family.
        :raises PermissionDenied: if the user is inactive or lacks ``perm``.
        """
        user = await self._member(actor, family_id)
        if user is None:
            return
        permissions = PermissionService(user, self.session)
        if not await permissions.has_permissions([perm.value]):
            raise PermissionDenied(f"missing permission {perm.value}")

    async def require_member(self, actor: Actor, family_id: uuid.UUID) -> None:
        """
        Ensure the actor is an active member of the family; no permission.

        :param actor: who performs the action; the system actor always passes.
        :param family_id: family being accessed.
        :raises NotFoundError: if the family is not the actor's own.
        :raises PermissionDenied: if the user is inactive.
        """
        await self._member(actor, family_id)

    async def _member(self, actor: Actor, family_id: uuid.UUID) -> User | None:
        if actor.is_system or actor.user_id is None:
            return None
        if actor.family_id != family_id:
            raise NotFoundError("resource")
        user = await self.users.get_by_id(actor.user_id)
        if user is None or user.family_id != family_id:
            raise NotFoundError("resource")
        if not user.is_active:
            raise PermissionDenied("user is inactive")
        return user

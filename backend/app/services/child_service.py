import uuid
from typing import Any

from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.child_query import ChildQuery
from app.dal.family_query import FamilyQuery
from app.db.sql.models.family import ChildProfile
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.dto.child import ChildProfileDTO, ChildProfileUpdate, ReminderDTO
from app.services.errors import NotFoundError, ValidationError
from app.services.permissions import Perm, Role

_WEEKDAYS = range(7)
_WEEKLY_TOTAL_MAX = 200
_REMINDERS_MAX = 14
_WEEKDAY_FIELDS = ("draft_weekday", "send_weekday")


class ChildService:
    """
    Business logic for the study settings of a child.

    Builds its own queries and :class:`~app.services.access_service.AccessService`
    from the session. The family is always the actor's own.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.queries = ChildQuery(session)
        self.family = FamilyQuery(session)
        self.access = AccessService(session)

    async def update_profile(
        self, actor: Actor, child_id: uuid.UUID, changes: ChildProfileUpdate
    ) -> ChildProfileDTO:
        """
        Change grade, language, schedule and reminders; needs ``child:manage``.

        Only fields that were set on ``changes`` apply; ``reminders``, when
        set, replaces the whole list.

        :param actor: who performs the action.
        :param child_id: child to change.
        :param changes: new values.
        :raises NotFoundError: if the child is not in the actor's family.
        :raises ValidationError: if a value is null or out of range.
        :return: the updated profile.
        """
        if actor.family_id is None:
            raise NotFoundError("family")
        await self.access.require(actor, actor.family_id, Perm.CHILD_MANAGE)
        member = await self.family.get_user_with_role(actor.family_id, child_id)
        profile = await self.queries.get_profile(child_id)
        if member is None or member[1] != Role.CHILD or profile is None:
            raise NotFoundError("child")
        values = changes.model_dump(exclude_unset=True, exclude={"reminders"})
        self._validate(values, changes)
        await self.queries.update_profile(profile, values)
        if "reminders" in changes.model_fields_set:
            slots = list(
                dict.fromkeys(
                    (item.weekday, item.time) for item in changes.reminders or []
                )
            )
            await self.queries.replace_reminders(child_id, slots)
        return await self._dto(profile)

    @staticmethod
    def _validate(values: dict[str, Any], changes: ChildProfileUpdate) -> None:
        nullable = [key for key, value in values.items() if value is None]
        if "reminders" in changes.model_fields_set and changes.reminders is None:
            nullable.append("reminders")
        if nullable:
            raise ValidationError(f"{', '.join(nullable)} must not be null")
        for field in _WEEKDAY_FIELDS:
            if field in values and values[field] not in _WEEKDAYS:
                raise ValidationError(f"{field} must be 0..6")
        total = values.get("weekly_total")
        if total is not None and not 1 <= total <= _WEEKLY_TOTAL_MAX:
            raise ValidationError(f"weekly_total must be 1..{_WEEKLY_TOTAL_MAX}")
        reminders = changes.reminders or []
        if len(reminders) > _REMINDERS_MAX:
            raise ValidationError(f"at most {_REMINDERS_MAX} reminders")
        if any(item.weekday not in _WEEKDAYS for item in reminders):
            raise ValidationError("reminder weekday must be 0..6")

    async def get_profile(self, actor: Actor, child_id: uuid.UUID) -> ChildProfileDTO:
        """
        Read a child's study settings.

        A parent needs ``child:manage``; a child may read only their own.

        :param actor: who performs the action.
        :param child_id: child to read.
        :raises NotFoundError: if the child is not in the actor's family.
        :raises PermissionDenied: if a child asks for another child's profile.
        :return: the profile.
        """
        if actor.family_id is None:
            raise NotFoundError("family")
        await self.access.require_member(actor, actor.family_id)
        member = await self.family.get_user_with_role(actor.family_id, child_id)
        profile = await self.queries.get_profile(child_id)
        if member is None or member[1] != Role.CHILD or profile is None:
            raise NotFoundError("child")
        if actor.user_id != child_id:
            await self.access.require(actor, actor.family_id, Perm.CHILD_MANAGE)
        return await self._dto(profile)

    async def _dto(self, profile: ChildProfile) -> ChildProfileDTO:
        reminders = await self.queries.list_reminders(profile.user_id)
        return ChildProfileDTO(
            user_id=profile.user_id,
            grade=profile.grade,
            language=profile.language,
            weekly_total=profile.weekly_total,
            draft_weekday=profile.draft_weekday,
            draft_time=profile.draft_time,
            send_weekday=profile.send_weekday,
            send_time=profile.send_time,
            use_generated=profile.use_generated,
            reminders=[
                ReminderDTO(weekday=item.weekday, time=item.time) for item in reminders
            ],
        )

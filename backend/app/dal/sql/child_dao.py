import uuid
from datetime import time as dt_time
from typing import Any

from sqlalchemy import delete
from sqlmodel import col, select

from app.dal.sql.base_query import BaseQuery
from app.db.sql.models.family import ChildProfile, ChildReminder


class ChildDAO(BaseQuery[ChildProfile]):
    """SQL queries for child profiles and reminders, via SQLModel."""

    _model = ChildProfile

    async def get_profile(self, user_id: uuid.UUID) -> ChildProfile | None:
        """
        Fetch the profile of a child.

        :param user_id: child user id.
        :return: the profile, or ``None`` if the user has none.
        """
        return await self.get(user_id)

    async def update_profile(
        self, profile: ChildProfile, values: dict[str, Any]
    ) -> None:
        """
        Overwrite profile fields.

        :param profile: profile to update.
        :param values: field names with new values.
        """
        for field, value in values.items():
            setattr(profile, field, value)
        await self.session.flush()

    async def list_reminders(self, child_id: uuid.UUID) -> list[ChildReminder]:
        """
        Fetch reminders of a child ordered by weekday and time.

        :param child_id: child user id.
        :return: the reminders.
        """
        result = await self.session.exec(
            select(ChildReminder)
            .where(ChildReminder.child_id == child_id)
            .order_by(col(ChildReminder.weekday), col(ChildReminder.time))
        )
        return list(result.all())

    async def replace_reminders(
        self, child_id: uuid.UUID, slots: list[tuple[int, dt_time]]
    ) -> None:
        """
        Replace all reminders of a child.

        :param child_id: child user id.
        :param slots: ``(weekday, time)`` pairs, already deduplicated.
        """
        await self.session.exec(
            delete(ChildReminder).where(col(ChildReminder.child_id) == child_id)
        )
        for weekday, slot_time in slots:
            values: dict[str, Any] = {
                "child_id": child_id,
                "weekday": weekday,
                "time": slot_time,
            }
            self.session.add(ChildReminder(**values))
        await self.session.flush()

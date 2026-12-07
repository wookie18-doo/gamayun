import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from functools import partial
from typing import Protocol
from zoneinfo import ZoneInfo

from loguru import logger
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.child_query import ChildQuery
from app.dal.tick_query import TickQuery
from app.db.sql.models.family import ChildProfile, Family
from app.services.actor import Actor
from app.services.after_commit import register_after_commit
from app.services.errors import DomainError, PermissionDenied
from app.services.planning.week_service import WeekService

DRAFT_WINDOW_MINUTES = 10
_DAYS_IN_WEEK = 7


class Reminder(Protocol):
    """Reminds a child about open tasks."""

    async def remind(self, child_id: uuid.UUID, left: int) -> None:
        """
        Send the reminder.

        :param child_id: child user id.
        :param left: number of tasks still open.
        """
        ...


@dataclass
class TickReport:
    """What one tick did."""

    sent: int = 0
    drafts: int = 0
    closed: int = 0
    reminders: int = 0


class TickService:
    """
    The one scheduled job of planning: runs every minute for every family.

    It sends weeks whose time has come, builds drafts when a child's draft
    time begins, closes weeks that are over and sends reminders. Family
    schedules live in the database, so the tick decides what is due.
    """

    def __init__(
        self,
        session: AsyncSession,
        weeks: WeekService,
        *,
        reminder: Reminder | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.session = session
        self.weeks = weeks
        self.reminder = reminder
        self.clock = clock or (lambda: datetime.now(UTC))
        self.queries = TickQuery(session)
        self.children = ChildQuery(session)

    async def run(self, actor: Actor) -> TickReport:
        """
        Do everything that is due right now.

        A failure of one week or child is logged and does not stop the rest.

        :param actor: the system actor.
        :raises PermissionDenied: if the actor is not the system.
        :return: counts of what was done.
        """
        if not actor.is_system:
            raise PermissionDenied("only the system may run the tick")
        report = TickReport()
        now = self.clock()
        for week_id in await self.weeks.due_week_ids(actor):
            if await self._guarded(partial(self.weeks.send, actor, week_id), f"send {week_id}"):
                report.sent += 1
        for family in await self.queries.families():
            local = now.astimezone(_zone(family))
            report.closed += await self._close_finished(actor, family, local.date())
            for profile in await self.queries.children(family.id):
                report.drafts += await self._draft(actor, profile, local)
                report.reminders += await self._remind(profile.user_id, local)
        return report

    async def _close_finished(
        self, actor: Actor, family: Family, today: date
    ) -> int:
        closed = 0
        for week in await self.queries.finished_weeks(family.id, today):
            if await self._guarded(
                partial(self.weeks.close, actor, week.id), f"close {week.id}"
            ):
                closed += 1
        return closed

    async def _draft(
        self, actor: Actor, profile: ChildProfile, local: datetime
    ) -> int:
        if local.weekday() != profile.draft_weekday:
            return 0
        passed = _minutes(local.time()) - _minutes(profile.draft_time)
        if not 0 <= passed < DRAFT_WINDOW_MINUTES:
            return 0
        starts_on = next_monday(local.date())
        existing = await self.weeks.weeks.get_by_child_start(profile.user_id, starts_on)
        if existing is not None:
            return 0
        built = await self._guarded(
            partial(self.weeks.build_draft, actor, profile.user_id, starts_on),
            f"draft for {profile.user_id}",
        )
        return 1 if built else 0

    async def _remind(self, child_id: uuid.UUID, local: datetime) -> int:
        if self.reminder is None:
            return 0
        slots = await self.children.list_reminders(child_id)
        due = [
            slot
            for slot in slots
            if slot.weekday == local.weekday()
            and (slot.time.hour, slot.time.minute) == (local.hour, local.minute)
        ]
        if not due:
            return 0
        left = await self.queries.open_tasks(child_id)
        if left <= 0:
            return 0
        register_after_commit(self.session, partial(self.reminder.remind, child_id, left))
        return 1

    async def _guarded(self, work: Callable[[], Awaitable[object]], what: str) -> bool:
        try:
            async with self.session.begin_nested():
                return bool(await work())
        except DomainError as exc:
            logger.warning("tick: {} skipped: {}", what, exc.message)
        except Exception:
            logger.exception("tick: {} failed", what)
        return False


def next_monday(today: date) -> date:
    """
    Find the start of the next week: the Monday after ``today``.

    :param today: a date.
    :return: the next Monday, a week later if ``today`` is a Monday.
    """
    ahead = (_DAYS_IN_WEEK - today.weekday()) % _DAYS_IN_WEEK
    return today + timedelta(days=ahead or _DAYS_IN_WEEK)


def _minutes(moment: time) -> int:
    return moment.hour * 60 + moment.minute


def _zone(family: Family) -> ZoneInfo:
    try:
        return ZoneInfo(family.timezone)
    except Exception:
        logger.warning("bad time zone {!r} of family {}", family.timezone, family.id)
        return ZoneInfo("UTC")

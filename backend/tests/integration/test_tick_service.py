import uuid
from datetime import UTC, date, datetime, time, timedelta

import pytest
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.child_query import ChildQuery
from app.dal.week_query import WeekQuery
from app.db.sql.models.enums import AssignmentStatus, WeekStatus
from app.services.actor import Actor
from app.services.after_commit import run_after_commit
from app.services.errors import PermissionDenied
from app.services.planning.tick_service import TickService
from tests.integration.checking_helpers import sent_week
from tests.integration.family_factories import actor_for
from tests.integration.planning_helpers import (
    add_math_exercises,
    make_child_family,
    set_math_plan,
    week_service,
)

FRIDAY = datetime(2026, 11, 27, 18, 5, tzinfo=UTC)
NEXT_MONDAY = date(2026, 11, 30)


class _Reminders:
    def __init__(self) -> None:
        self.sent: list[tuple[uuid.UUID, int]] = []

    async def remind(self, child_id: uuid.UUID, left: int) -> None:
        self.sent.append((child_id, left))


def _tick(
    session: AsyncSession, now: datetime, reminder: _Reminders | None = None
) -> TickService:
    return TickService(
        session,
        week_service(session, clock=lambda: now),
        reminder=reminder,
        clock=lambda: now,
    )


async def _planned(session: AsyncSession):  # noqa: ANN202
    fam = await make_child_family(
        session, draft_weekday=4, draft_time=time(18, 0)
    )
    await set_math_plan(session, fam, total=2)
    await add_math_exercises(session, fam, 6)
    return fam


async def test_draft_is_built_once_when_its_time_begins(
    dbsession: AsyncSession,
) -> None:
    """The draft for next Monday appears at the draft time, once."""
    fam = await _planned(dbsession)
    report = await _tick(dbsession, FRIDAY).run(Actor.system())
    assert report.drafts == 1
    week = await WeekQuery(dbsession).get_by_child_start(fam.child.id, NEXT_MONDAY)
    assert week is not None
    assert week.status == WeekStatus.DRAFT
    again = await _tick(dbsession, FRIDAY + timedelta(minutes=1)).run(Actor.system())
    assert again.drafts == 0


@pytest.mark.parametrize("shift", [-6, 5, 60])
async def test_no_draft_outside_the_window(
    dbsession: AsyncSession, shift: int
) -> None:
    """Before the draft time and after its ten minutes nothing is built."""
    await _planned(dbsession)
    report = await _tick(dbsession, FRIDAY + timedelta(minutes=shift)).run(
        Actor.system()
    )
    assert report.drafts == 0
    other_day = await _tick(dbsession, FRIDAY + timedelta(days=1)).run(Actor.system())
    assert other_day.drafts == 0


async def test_a_child_without_a_plan_does_not_stop_the_tick(
    dbsession: AsyncSession,
) -> None:
    """A failing draft is logged and skipped; the tick still finishes."""
    fam = await make_child_family(dbsession, draft_weekday=4, draft_time=time(18, 0))
    report = await _tick(dbsession, FRIDAY).run(Actor.system())
    assert report.drafts == 0
    assert (
        await WeekQuery(dbsession).get_by_child_start(fam.child.id, NEXT_MONDAY) is None
    )


async def test_due_weeks_are_sent(dbsession: AsyncSession) -> None:
    """A scheduled week is sent when its time has come."""
    fam = await _planned(dbsession)
    service = week_service(dbsession, clock=lambda: FRIDAY)
    actor = actor_for(fam.parent)
    week = await service.build_draft(actor, fam.child.id, NEXT_MONDAY)
    await service.approve(actor, week.id, FRIDAY + timedelta(hours=12))
    early = await _tick(dbsession, FRIDAY + timedelta(hours=1)).run(Actor.system())
    assert early.sent == 0
    late = await _tick(dbsession, FRIDAY + timedelta(hours=13)).run(Actor.system())
    assert late.sent == 1
    sent = await WeekQuery(dbsession).get(week.id)
    assert sent is not None
    assert sent.status == WeekStatus.SENT


async def test_finished_weeks_are_closed_and_carried(dbsession: AsyncSession) -> None:
    """A week past its seven days closes; open tasks move to the next draft."""
    fam = await _planned(dbsession)
    assignments = await sent_week(dbsession, fam, [("math", "numeric")] * 2)
    monday = datetime(2026, 11, 30, 9, 0, tzinfo=UTC)
    report = await _tick(dbsession, monday).run(Actor.system())
    assert report.closed == 1
    assert [a.status for a in assignments] == [AssignmentStatus.CARRIED_OVER] * 2
    following = await WeekQuery(dbsession).next_week(fam.child.id, date(2026, 11, 23))
    assert following is not None
    assert following.starts_on == date(2026, 11, 30)


async def test_reminders_fire_on_their_minute_when_tasks_are_open(
    dbsession: AsyncSession,
) -> None:
    """A reminder is sent at its weekday and minute, and only with open tasks."""
    fam = await _planned(dbsession)
    await ChildQuery(dbsession).replace_reminders(fam.child.id, [(2, time(17, 0))])
    wednesday = datetime(2026, 11, 25, 17, 0, tzinfo=UTC)
    quiet = _Reminders()
    await _tick(dbsession, wednesday, quiet).run(Actor.system())
    await run_after_commit(dbsession)
    assert quiet.sent == []
    await sent_week(dbsession, fam, [("math", "numeric")] * 3)
    loud = _Reminders()
    report = await _tick(dbsession, wednesday, loud).run(Actor.system())
    await run_after_commit(dbsession)
    assert report.reminders == 1
    assert loud.sent == [(fam.child.id, 3)]
    wrong_minute = _Reminders()
    await _tick(dbsession, wednesday + timedelta(minutes=1), wrong_minute).run(
        Actor.system()
    )
    await run_after_commit(dbsession)
    assert wrong_minute.sent == []


async def test_only_the_system_runs_the_tick(dbsession: AsyncSession) -> None:
    """A parent cannot trigger the tick."""
    fam = await _planned(dbsession)
    with pytest.raises(PermissionDenied):
        await _tick(dbsession, FRIDAY).run(actor_for(fam.parent))

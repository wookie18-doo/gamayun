from datetime import date, timedelta

import pytest
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.week_query import WeekQuery
from app.db.sql.models.enums import (
    AssignmentStatus,
    ExerciseOrigin,
    ExerciseStatus,
    Grade,
    WeekStatus,
)
from app.db.sql.models.exercise import Exercise
from app.services.actor import Actor
from app.services.after_commit import run_after_commit
from app.services.dto.exercise import ExerciseUpdate
from app.services.dto.week import Wish
from app.services.errors import (
    ConflictError,
    NotFoundError,
    PermissionDenied,
    ValidationError,
)
from app.dal.subject_query import SubjectQuery
from tests.fakes import FakeWeekNotifier
from tests.integration.content_factories import subject_id_of, task_type_id_of
from tests.integration.family_factories import FamilyFixture, actor_for, make_family
from tests.integration.planning_helpers import (
    NOW,
    add_math_exercises,
    make_child_family,
    set_math_plan,
    week_service,
)

MONDAY = date(2026, 11, 30)


async def _ready(
    session: AsyncSession, total: int = 4, pool: int = 12
) -> FamilyFixture:
    fam = await make_child_family(session)
    await set_math_plan(session, fam, total=total)
    await add_math_exercises(session, fam, pool)
    await add_math_exercises(session, fam, pool, grade=Grade.G2)
    return fam


async def test_build_draft_fills_the_plan_without_repeats(
    dbsession: AsyncSession,
) -> None:
    """The draft has the planned number of distinct tasks and is idempotent."""
    fam = await _ready(dbsession)
    notifier = FakeWeekNotifier()
    service = week_service(dbsession, notifier=notifier)
    week = await service.build_draft(actor_for(fam.parent), fam.child.id, MONDAY)
    assert week.status == WeekStatus.DRAFT
    assert len(week.assignments) == 4
    assert week.shortfalls == []
    assert len({item.exercise.id for item in week.assignments}) == 4
    assert all(item.status == AssignmentStatus.DRAFT for item in week.assignments)
    assert [item.position for item in week.assignments] == [0, 1, 2, 3]
    again = await service.build_draft(actor_for(fam.parent), fam.child.id, MONDAY)
    assert again.id == week.id
    assert len(again.assignments) == 4
    await run_after_commit(dbsession)
    assert notifier.events == [("draft_ready", week.id)]


async def test_build_draft_reports_shortfall(dbsession: AsyncSession) -> None:
    """With too few exercises the draft says what is missing."""
    fam = await make_child_family(dbsession)
    await set_math_plan(dbsession, fam, total=3)
    await add_math_exercises(dbsession, fam, 1)
    week = await week_service(dbsession).build_draft(
        actor_for(fam.parent), fam.child.id, MONDAY
    )
    assert len(week.assignments) == 1
    assert sum(item.missing for item in week.shortfalls) == 2
    assert week.shortfalls[0].subject_code == "math"


async def test_build_draft_needs_a_plan(dbsession: AsyncSession) -> None:
    """A child without a plan gets a validation error."""
    fam = await make_child_family(dbsession)
    with pytest.raises(ValidationError, match="no subjects"):
        await week_service(dbsession).build_draft(
            actor_for(fam.parent), fam.child.id, MONDAY
        )


async def test_build_draft_skips_solved_tasks(dbsession: AsyncSession) -> None:
    """Exercises a child already had are not picked again."""
    fam = await make_child_family(dbsession)
    await set_math_plan(dbsession, fam, total=2)
    await add_math_exercises(dbsession, fam, 4)
    await add_math_exercises(dbsession, fam, 4, grade=Grade.G2)
    service = week_service(dbsession)
    first = await service.build_draft(actor_for(fam.parent), fam.child.id, MONDAY)
    second = await service.build_draft(
        actor_for(fam.parent), fam.child.id, MONDAY + timedelta(days=7)
    )
    used = {item.exercise.id for item in first.assignments}
    assert used.isdisjoint({item.exercise.id for item in second.assignments})


async def test_regenerate_all_keeps_locked_tasks(dbsession: AsyncSession) -> None:
    """Locked tasks survive; the rest are replaced and the count is kept."""
    fam = await _ready(dbsession)
    service = week_service(dbsession)
    actor = actor_for(fam.parent)
    week = await service.build_draft(actor, fam.child.id, MONDAY)
    kept = week.assignments[0]
    await service.lock(actor, kept.id)
    again = await service.regenerate_all(actor, week.id)
    assert len(again.assignments) == 4
    assert kept.exercise.id in {item.exercise.id for item in again.assignments}
    replaced = {item.exercise.id for item in week.assignments[1:]}
    assert replaced.isdisjoint({item.exercise.id for item in again.assignments[1:]})


async def test_regenerate_one_applies_the_wish(dbsession: AsyncSession) -> None:
    """A replacement honours the level wish and differs from the old task."""
    fam = await make_child_family(dbsession)
    await set_math_plan(dbsession, fam, total=1)
    await add_math_exercises(dbsession, fam, 3, level=3)
    await add_math_exercises(dbsession, fam, 3, level=2)
    service = week_service(dbsession)
    actor = actor_for(fam.parent)
    week = await service.build_draft(actor, fam.child.id, MONDAY)
    old = week.assignments[0].exercise
    replaced = await service.regenerate_one(
        actor, week.assignments[0].id, Wish(level_delta=-1)
    )
    assert replaced.exercise.id != old.id
    assert replaced.exercise.level in (2, 3)


async def test_regenerate_one_without_match_fails(dbsession: AsyncSession) -> None:
    """When nothing else fits the call fails and keeps the task."""
    fam = await make_child_family(dbsession)
    await set_math_plan(dbsession, fam, total=1)
    await add_math_exercises(dbsession, fam, 1)
    service = week_service(dbsession)
    actor = actor_for(fam.parent)
    week = await service.build_draft(actor, fam.child.id, MONDAY)
    with pytest.raises(ValidationError, match="no matching"):
        await service.regenerate_one(actor, week.assignments[0].id)


async def test_edit_makes_a_copy(dbsession: AsyncSession) -> None:
    """Editing a task leaves the base exercise and points at an edited copy."""
    fam = await _ready(dbsession)
    service = week_service(dbsession)
    actor = actor_for(fam.parent)
    week = await service.build_draft(actor, fam.child.id, MONDAY)
    target = week.assignments[0]
    edited = await service.edit(
        actor, target.id, ExerciseUpdate(hints=["think twice"])
    )
    assert edited.exercise.id != target.exercise.id
    assert edited.exercise.origin == ExerciseOrigin.EDITED
    assert edited.exercise.hints == ["think twice"]
    original = await dbsession.get(Exercise, target.exercise.id)
    assert original is not None
    assert original.hints == []


async def test_add_remove_and_duplicates(dbsession: AsyncSession) -> None:
    """Tasks can be added and removed; a duplicate is a conflict."""
    fam = await _ready(dbsession)
    extra = (await add_math_exercises(dbsession, fam, 1))[0]
    service = week_service(dbsession)
    actor = actor_for(fam.parent)
    week = await service.build_draft(actor, fam.child.id, MONDAY)
    added = await service.add(actor, week.id, extra.id)
    assert added.position == 4
    with pytest.raises(ConflictError):
        await service.add(actor, week.id, extra.id)
    await service.remove(actor, added.id)
    assert len((await service.get(actor, week.id)).assignments) == 4


async def test_approve_now_sends_and_promotes(dbsession: AsyncSession) -> None:
    """Approving without a time issues the tasks and approves new cards."""
    fam = await _ready(dbsession)
    notifier = FakeWeekNotifier()
    service = week_service(dbsession, notifier=notifier)
    actor = actor_for(fam.parent)
    week = await service.build_draft(actor, fam.child.id, MONDAY)
    edited = await service.edit(actor, week.assignments[0].id, ExerciseUpdate(level=5))
    assert edited.exercise.status == ExerciseStatus.CANDIDATE
    sent = await service.approve(actor, week.id)
    assert sent.status == WeekStatus.SENT
    assert sent.sent_at == NOW
    assert sent.approved_by == fam.parent.id
    assert all(item.status == AssignmentStatus.ISSUED for item in sent.assignments)
    card = await dbsession.get(Exercise, edited.exercise.id)
    assert card is not None
    assert card.status == ExerciseStatus.APPROVED
    await run_after_commit(dbsession)
    assert ("week_sent", week.id) in notifier.events


async def test_approve_in_the_future_schedules(dbsession: AsyncSession) -> None:
    """A future time schedules the week; the child sees nothing yet."""
    fam = await _ready(dbsession)
    service = week_service(dbsession)
    actor = actor_for(fam.parent)
    week = await service.build_draft(actor, fam.child.id, MONDAY)
    when = NOW + timedelta(days=2)
    scheduled = await service.approve(actor, week.id, when)
    assert scheduled.status == WeekStatus.SCHEDULED
    assert scheduled.send_at == when
    assert all(item.status == AssignmentStatus.APPROVED for item in scheduled.assignments)
    with pytest.raises(ConflictError):
        await service.remove(actor, scheduled.assignments[0].id)
    moved = await service.reschedule(actor, week.id, when + timedelta(hours=1))
    assert moved.send_at == when + timedelta(hours=1)
    with pytest.raises(ValidationError):
        await service.reschedule(actor, week.id, NOW - timedelta(hours=1))
    back = await service.unschedule(actor, week.id)
    assert back.status == WeekStatus.DRAFT
    assert back.send_at is None
    assert all(item.status == AssignmentStatus.DRAFT for item in back.assignments)


async def test_approve_rejects_naive_time_empty_and_repeat(
    dbsession: AsyncSession,
) -> None:
    """Naive times, empty weeks and approving twice are refused."""
    fam = await _ready(dbsession)
    service = week_service(dbsession)
    actor = actor_for(fam.parent)
    week = await service.build_draft(actor, fam.child.id, MONDAY)
    with pytest.raises(ValidationError, match="time zone"):
        await service.approve(actor, week.id, NOW.replace(tzinfo=None))
    await service.approve(actor, week.id)
    with pytest.raises(ConflictError):
        await service.approve(actor, week.id)
    empty = await WeekQuery(dbsession).create(
        family_id=fam.family.id,
        child_id=fam.child.id,
        starts_on=MONDAY + timedelta(days=14),
        status=WeekStatus.DRAFT,
    )
    with pytest.raises(ValidationError, match="no tasks"):
        await service.approve(actor, empty.id)


async def test_tick_sends_only_due_weeks(dbsession: AsyncSession) -> None:
    """Only the system sends, and only weeks whose time has come."""
    fam = await _ready(dbsession)
    service = week_service(dbsession)
    actor = actor_for(fam.parent)
    week = await service.build_draft(actor, fam.child.id, MONDAY)
    await service.approve(actor, week.id, NOW + timedelta(hours=1))
    system = Actor.system()
    assert await service.due_week_ids(system) == []
    due = week_service(dbsession, clock=lambda: NOW + timedelta(hours=2))
    assert await due.due_week_ids(system) == [week.id]
    assert await due.send(system, week.id) is True
    assert await due.send(system, week.id) is False
    assert (await due.get(system, week.id)).status == WeekStatus.SENT
    with pytest.raises(PermissionDenied):
        await due.send(actor, week.id)


async def test_close_carries_only_issued_tasks(dbsession: AsyncSession) -> None:
    """Issued tasks move to the next week; submitted ones stay."""
    fam = await _ready(dbsession)
    service = week_service(dbsession)
    actor = actor_for(fam.parent)
    system = Actor.system()
    week = await service.build_draft(actor, fam.child.id, MONDAY)
    await service.approve(actor, week.id)
    rows = await WeekQuery(dbsession).list_assignments(week.id)
    rows[0].status = AssignmentStatus.SUBMITTED
    rows[1].status = AssignmentStatus.AWAITING_PARENT
    await dbsession.flush()
    assert await service.close(system, week.id) is True
    assert await service.close(system, week.id) is False
    after = await WeekQuery(dbsession).list_assignments(week.id)
    assert [item.status for item in after] == [
        AssignmentStatus.SUBMITTED,
        AssignmentStatus.AWAITING_PARENT,
        AssignmentStatus.CARRIED_OVER,
        AssignmentStatus.CARRIED_OVER,
    ]
    following = await WeekQuery(dbsession).next_week(fam.child.id, MONDAY)
    assert following is not None
    assert following.starts_on == MONDAY + timedelta(days=7)
    assert following.status == WeekStatus.DRAFT
    carried = [
        item
        for item in await WeekQuery(dbsession).list_assignments(following.id)
        if item.carried_from_id is not None
    ]
    assert {item.carried_from_id for item in carried} == {rows[2].id, rows[3].id}
    assert {item.exercise_id for item in carried} == {
        rows[2].exercise_id,
        rows[3].exercise_id,
    }


async def test_carried_tasks_count_against_the_limit(dbsession: AsyncSession) -> None:
    """Carried tasks take places, so the next draft does not grow."""
    fam = await _ready(dbsession)
    service = week_service(dbsession)
    actor = actor_for(fam.parent)
    system = Actor.system()
    week = await service.build_draft(actor, fam.child.id, MONDAY)
    await service.approve(actor, week.id)
    await service.close(system, week.id)
    following = await WeekQuery(dbsession).next_week(fam.child.id, MONDAY)
    assert following is not None
    dto = await service.get(actor, following.id)
    assert len(dto.assignments) == 4
    assert sum(item.carried for item in dto.assignments) == 4
    refreshed = await service.regenerate_all(actor, following.id)
    assert len(refreshed.assignments) == 4
    assert all(item.carried for item in refreshed.assignments)


async def test_draft_reserves_places_of_issued_tasks(dbsession: AsyncSession) -> None:
    """A draft built before the close leaves room for tasks still issued."""
    fam = await _ready(dbsession)
    service = week_service(dbsession)
    actor = actor_for(fam.parent)
    week = await service.build_draft(actor, fam.child.id, MONDAY)
    await service.approve(actor, week.id)
    draft = await service.build_draft(
        actor, fam.child.id, MONDAY + timedelta(days=7)
    )
    assert draft.assignments == []
    assert await service.close(Actor.system(), week.id) is True
    full = await service.get(actor, draft.id)
    assert len(full.assignments) == 4
    assert all(item.carried for item in full.assignments)


async def test_foreign_family_and_roles(dbsession: AsyncSession) -> None:
    """Other families get 404; the child may not edit weeks."""
    fam = await _ready(dbsession)
    other = await make_family(dbsession)
    service = week_service(dbsession)
    week = await service.build_draft(actor_for(fam.parent), fam.child.id, MONDAY)
    with pytest.raises(NotFoundError):
        await service.get(actor_for(other.parent), week.id)
    with pytest.raises(NotFoundError):
        await service.build_draft(actor_for(other.parent), fam.child.id, MONDAY)
    with pytest.raises(PermissionDenied):
        await service.get(actor_for(fam.child), week.id)
    with pytest.raises(PermissionDenied):
        await service.approve(actor_for(fam.child), week.id)
    assert (await service.get(actor_for(fam.owner), week.id)).id == week.id


async def test_list_weeks_summaries(dbsession: AsyncSession) -> None:
    """Listings carry totals and newest weeks come first."""
    fam = await _ready(dbsession)
    service = week_service(dbsession)
    actor = actor_for(fam.parent)
    first = await service.build_draft(actor, fam.child.id, MONDAY)
    second = await service.build_draft(
        actor, fam.child.id, MONDAY + timedelta(days=7)
    )
    summaries = await service.list_weeks(actor, fam.child.id)
    assert [item.id for item in summaries] == [second.id, first.id]
    assert summaries[1].total == 4
    assert summaries[1].done == 0


class _Generator:
    """A slot generator that stores a fresh exercise for every slot."""

    def __init__(self, session: AsyncSession, fam) -> None:  # noqa: ANN001
        self.session = session
        self.fam = fam
        self.slots: list = []

    async def generate_for_slot(self, family_id, slot, note=None):  # noqa: ANN001, ANN201
        self.slots.append((slot, note))
        [created] = await add_math_exercises(
            self.session,
            self.fam,
            1,
            status=ExerciseStatus.CANDIDATE,
            origin=ExerciseOrigin.GENERATED,
            grade=slot.grade,
        )
        return created.id


async def test_generator_fills_places_the_base_cannot(dbsession: AsyncSession) -> None:
    """Missing tasks are generated; generated cards are approved with the week."""
    fam = await make_child_family(dbsession)
    await set_math_plan(dbsession, fam, total=3)
    generator = _Generator(dbsession, fam)
    service = week_service(dbsession, generator=generator)
    actor = actor_for(fam.parent)
    week = await service.build_draft(actor, fam.child.id, MONDAY)
    assert len(week.assignments) == 3
    assert week.shortfalls == []
    assert len(generator.slots) == 3
    assert all(item.exercise.origin == ExerciseOrigin.GENERATED for item in week.assignments)
    sent = await service.approve(actor, week.id)
    assert all(item.status == AssignmentStatus.ISSUED for item in sent.assignments)
    card = await dbsession.get(Exercise, week.assignments[0].exercise.id)
    assert card is not None
    assert card.status == ExerciseStatus.APPROVED


async def test_generated_tasks_can_be_switched_off(dbsession: AsyncSession) -> None:
    """With use_generated off the generator is not asked and places stay open."""
    fam = await make_child_family(dbsession, use_generated=False)
    await set_math_plan(dbsession, fam, total=2)
    generator = _Generator(dbsession, fam)
    week = await week_service(dbsession, generator=generator).build_draft(
        actor_for(fam.parent), fam.child.id, MONDAY
    )
    assert generator.slots == []
    assert week.assignments == []
    assert sum(item.missing for item in week.shortfalls) == 2


async def test_regenerate_one_by_task_type_code(dbsession: AsyncSession) -> None:
    """A task type code in the wish picks an exercise of that type."""
    fam = await make_child_family(dbsession)
    await set_math_plan(dbsession, fam, total=1)
    await add_math_exercises(dbsession, fam, 2)
    expression_id = await task_type_id_of(dbsession, "expression")
    await add_math_exercises(dbsession, fam, 2, task_type_id=expression_id)
    service = week_service(dbsession)
    actor = actor_for(fam.parent)
    week = await service.build_draft(actor, fam.child.id, MONDAY)

    replaced = await service.regenerate_one(
        actor, week.assignments[0].id, Wish(task_type_code="expression")
    )

    assert replaced.task_type_code == "expression"
    assert replaced.exercise.task_type_code == "expression"


async def test_regenerate_one_by_topic_code(dbsession: AsyncSession) -> None:
    """A topic code in the wish picks an exercise of that topic."""
    fam = await make_child_family(dbsession)
    await set_math_plan(dbsession, fam, total=1)
    await add_math_exercises(dbsession, fam, 2)
    subject_id = await subject_id_of(dbsession)
    topic_id = (await SubjectQuery(dbsession).topic_ids(subject_id))[
        "addition_subtraction"
    ]
    await add_math_exercises(dbsession, fam, 2, topic_id=topic_id)
    service = week_service(dbsession)
    actor = actor_for(fam.parent)
    week = await service.build_draft(actor, fam.child.id, MONDAY)

    replaced = await service.regenerate_one(
        actor, week.assignments[0].id, Wish(topic_code="addition_subtraction")
    )

    assert replaced.exercise.topic_code == "addition_subtraction"


async def test_regenerate_one_rejects_unknown_codes(dbsession: AsyncSession) -> None:
    """Unknown or foreign-subject codes are validation errors."""
    fam = await make_child_family(dbsession)
    await set_math_plan(dbsession, fam, total=1)
    await add_math_exercises(dbsession, fam, 3)
    service = week_service(dbsession)
    actor = actor_for(fam.parent)
    week = await service.build_draft(actor, fam.child.id, MONDAY)
    target = week.assignments[0].id

    for wish in (
        Wish(task_type_code="nope"),
        Wish(task_type_code="missing_letter"),
        Wish(topic_code="nope"),
    ):
        with pytest.raises(ValidationError, match="unknown"):
            await service.regenerate_one(actor, target, wish)

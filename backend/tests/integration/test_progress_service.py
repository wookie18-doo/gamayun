from datetime import date

import pytest
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.sql.models.enums import AssignmentStatus
from app.db.sql.models.progress import SkillLevel
from app.services.errors import NotFoundError
from app.services.permissions import Role
from app.services.progress_service import ProgressService
from tests.integration.checking_helpers import child_with_week, topic_id
from tests.integration.family_factories import actor_for, make_family, make_user

MATH = ("math", "numeric")


async def test_progress_shows_levels_errors_and_the_week(
    dbsession: AsyncSession,
) -> None:
    """Levels per topic, topics with errors and the week's counters."""
    topic = await topic_id(dbsession)
    fam, assignments = await child_with_week(dbsession, [MATH] * 5, topic_id=topic)
    dbsession.add(SkillLevel(child_id=fam.child.id, topic_id=topic, level=6, attempts=4, correct=3))
    for item, status in zip(
        assignments,
        [
            AssignmentStatus.DONE,
            AssignmentStatus.NOT_DONE,
            AssignmentStatus.NOT_DONE,
            AssignmentStatus.AWAITING_PARENT,
            AssignmentStatus.ISSUED,
        ],
        strict=True,
    ):
        item.status = status
    assignments[4].carried_from_id = assignments[0].id
    await dbsession.flush()
    progress = await ProgressService(dbsession).get_progress(
        actor_for(fam.parent), fam.child.id, today=date(2026, 11, 25)
    )
    [level] = progress.levels
    assert (level.subject_code, level.level, level.attempts, level.correct) == ("math", 6, 4, 3)
    [error] = progress.error_topics
    assert (error.subject_code, error.errors) == ("math", 2)
    week = progress.week
    assert week is not None
    assert (week.total, week.done, week.not_done, week.checking, week.to_do, week.carried) == (
        5,
        1,
        2,
        1,
        1,
        1,
    )


async def test_progress_without_data_is_empty(dbsession: AsyncSession) -> None:
    """A child with no history has empty lists and no week."""
    fam = await make_family(dbsession)
    progress = await ProgressService(dbsession).get_progress(
        actor_for(fam.owner), fam.child.id
    )
    assert progress.levels == []
    assert progress.error_topics == []
    assert progress.week is None


async def test_old_errors_fall_out_of_the_window(dbsession: AsyncSession) -> None:
    """Errors older than four weeks are not typical errors any more."""
    topic = await topic_id(dbsession)
    fam, assignments = await child_with_week(dbsession, [MATH], topic_id=topic)
    assignments[0].status = AssignmentStatus.NOT_DONE
    await dbsession.flush()
    later = await ProgressService(dbsession).get_progress(
        actor_for(fam.parent), fam.child.id, today=date(2027, 3, 1)
    )
    assert later.error_topics == []


async def test_who_may_look(dbsession: AsyncSession) -> None:
    """A child sees only their own progress; other families and non-children get 404."""
    fam = await make_family(dbsession)
    sibling = await make_user(dbsession, fam.family.id, Role.CHILD)
    other = await make_family(dbsession)
    service = ProgressService(dbsession)
    assert (await service.get_progress(actor_for(fam.child), fam.child.id)).child_id == fam.child.id
    with pytest.raises(NotFoundError):
        await service.get_progress(actor_for(fam.child), sibling.id)
    with pytest.raises(NotFoundError):
        await service.get_progress(actor_for(other.parent), fam.child.id)
    with pytest.raises(NotFoundError):
        await service.get_progress(actor_for(fam.parent), fam.parent.id)

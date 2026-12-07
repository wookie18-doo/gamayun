from datetime import date

import pytest
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.exercise_query import ExerciseQuery
from app.services.errors import NotFoundError
from app.services.media_service import MediaService
from app.services.planning.child_view_service import ChildViewService
from app.services.subjects.registry import SubjectDeps, build_default_registry
from tests.fakes import FakeLLM, FakeStorage
from tests.integration.content_factories import make_exercise
from tests.integration.family_factories import actor_for
from tests.integration.planning_helpers import (
    add_math_exercises,
    make_child_family,
    set_math_plan,
    week_service,
)

MONDAY = date(2026, 11, 30)


async def test_the_child_task_view_never_lists_answer_pictures(
    dbsession: AsyncSession,
) -> None:
    """The reference drawing must not reach the child or the bot."""
    fam = await make_child_family(dbsession)
    await set_math_plan(dbsession, fam, total=1)
    media = ExerciseQuery(dbsession).media
    for index, exercise in enumerate(await add_math_exercises(dbsession, fam, 3)):
        await media.create(
            exercise_id=exercise.id,
            position=0,
            storage_key=f"cond/{index}.png",
            mime="image/png",
        )
        await media.create(
            exercise_id=exercise.id,
            position=0,
            storage_key=f"ans/{index}.png",
            mime="image/png",
            is_answer=True,
        )
    service = week_service(dbsession)
    parent = actor_for(fam.parent)
    week = await service.build_draft(parent, fam.child.id, MONDAY)
    await service.approve(parent, week.id)
    registry = build_default_registry(SubjectDeps(llm=FakeLLM()))

    view = await ChildViewService(dbsession, registry).task(
        actor_for(fam.child), week.assignments[0].id
    )

    assert len(view.image_keys) == 1
    assert view.image_keys[0].startswith("cond/")


async def test_a_child_cannot_read_an_answer_picture(dbsession: AsyncSession) -> None:
    """A parent reads both kinds of pictures; a child only the condition's."""
    fam = await make_child_family(dbsession)
    storage = FakeStorage()
    for key in ("cond/0.png", "ans/0.png"):
        await storage.put(key, b"png", "image/png")
    exercise = await make_exercise(dbsession, fam.family.id)
    media = ExerciseQuery(dbsession).media
    await media.create(
        exercise_id=exercise.id, position=0, storage_key="cond/0.png", mime="image/png"
    )
    await media.create(
        exercise_id=exercise.id,
        position=0,
        storage_key="ans/0.png",
        mime="image/png",
        is_answer=True,
    )
    service = MediaService(dbsession, storage)

    assert await service.read(actor_for(fam.parent), "ans/0.png") == b"png"
    assert await service.read(actor_for(fam.parent), "cond/0.png") == b"png"
    assert await service.read(actor_for(fam.child), "cond/0.png") == b"png"
    with pytest.raises(NotFoundError):
        await service.read(actor_for(fam.child), "ans/0.png")

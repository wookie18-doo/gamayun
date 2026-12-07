from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.exercise_query import ExerciseQuery
from tests.integration.content_factories import make_exercise
from tests.integration.family_factories import make_family


async def _two_pictures(session: AsyncSession) -> tuple[ExerciseQuery, object, object]:
    fam = await make_family(session)
    exercise = await make_exercise(session, fam.family.id)
    query = ExerciseQuery(session)
    await query.media.create(
        exercise_id=exercise.id, position=0, storage_key="c/0.png", mime="image/png"
    )
    await query.media.create(
        exercise_id=exercise.id,
        position=0,
        storage_key="a/0.png",
        mime="image/png",
        is_answer=True,
    )
    return query, exercise, fam


async def test_list_can_be_limited_to_one_role(dbsession: AsyncSession) -> None:
    """By default both roles come back; the flag narrows to one."""
    query, exercise, _ = await _two_pictures(dbsession)
    ids = [exercise.id]  # type: ignore[attr-defined]

    both = await query.media.list_by_exercises(ids)
    condition = await query.media.list_by_exercises(ids, answer=False)
    answer = await query.media.list_by_exercises(ids, answer=True)

    assert {m.storage_key for m in both} == {"c/0.png", "a/0.png"}
    assert [m.storage_key for m in condition] == ["c/0.png"]
    assert [m.storage_key for m in answer] == ["a/0.png"]


async def test_delete_can_be_limited_to_one_role(dbsession: AsyncSession) -> None:
    """Deleting the answer pictures leaves the condition pictures alone."""
    query, exercise, _ = await _two_pictures(dbsession)
    ids = [exercise.id]  # type: ignore[attr-defined]

    await query.media.delete_by_exercises(ids, answer=True)

    rows = await query.media.list_by_exercises(ids)
    assert [m.storage_key for m in rows] == ["c/0.png"]


async def test_media_visible_can_hide_answer_pictures(dbsession: AsyncSession) -> None:
    """A reader who may not see answers is told the key is not visible."""
    query, _, fam = await _two_pictures(dbsession)
    family_id = fam.family.id

    assert await query.media_visible("a/0.png", family_id)
    assert await query.media_visible("c/0.png", family_id, include_answer=False)
    assert not await query.media_visible("a/0.png", family_id, include_answer=False)

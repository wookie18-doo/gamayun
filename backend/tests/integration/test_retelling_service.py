import pytest
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.embedding_query import EmbeddingQuery
from app.db.sql.models.enums import EmbeddingPurpose, ExerciseStatus
from app.services.actor import Actor
from app.services.after_commit import run_after_commit
from app.services.content.exercise_service import EMBED_JOB, ExerciseService
from app.services.dto.exercise import ExerciseUpdate
from app.services.errors import PermissionDenied
from app.services.retelling.service import RetellingService
from app.services.retelling.store import EmbeddingStore
from app.services.subjects.base import SubmissionInput
from app.services.subjects.registry import SubjectDeps, build_default_registry
from app.services.subjects.retelling import RetellingModule
from tests.fakes import FakeEmbedder, FakeJobDispatcher, FakeLLM, FakeStorage, StaticSessionFactory
from tests.integration.content_factories import make_exercise, subject_id_of, task_type_id_of
from tests.integration.family_factories import actor_for, make_family

TEXT = "Кот спал дома. Пёс бежал в лес. Потом они пошли в дом."


async def _retelling(session: AsyncSession, family_id, text: str = TEXT):  # noqa: ANN001, ANN202
    return await make_exercise(
        session,
        family_id,
        subject_id=await subject_id_of(session, "retelling"),
        task_type_id=await task_type_id_of(session, "retell"),
        status=ExerciseStatus.APPROVED,
        body={"title": "Друзья", "text": text},
        answer=None,
    )


async def test_embed_exercise_stores_full_and_sentence_vectors(
    dbsession: AsyncSession,
) -> None:
    """One full-text row and one row per sentence, with model and dimension."""
    fam = await make_family(dbsession)
    exercise = await _retelling(dbsession, fam.family.id)
    embedder = FakeEmbedder(dim=1536)
    service = RetellingService(dbsession, embedder)
    assert await service.embed_exercise(Actor.system(), exercise.id) is True
    rows = await EmbeddingQuery(dbsession).for_exercise(exercise.id)
    assert [(row.purpose, row.idx) for row in rows] == [
        (EmbeddingPurpose.FULL, 0),
        (EmbeddingPurpose.SENTENCE, 0),
        (EmbeddingPurpose.SENTENCE, 1),
        (EmbeddingPurpose.SENTENCE, 2),
    ]
    assert rows[0].text == TEXT
    assert {row.model for row in rows} == {"fake-embedding"}
    assert {row.dim for row in rows} == {1536}
    assert [row.text for row in rows[1:]] == [
        "Кот спал дома.",
        "Пёс бежал в лес.",
        "Потом они пошли в дом.",
    ]
    assert await service.embed_exercise(Actor.system(), exercise.id) is True
    assert len(await EmbeddingQuery(dbsession).for_exercise(exercise.id)) == 4


async def test_embed_skips_other_subjects_and_needs_the_system(
    dbsession: AsyncSession,
) -> None:
    """Math exercises are ignored; users cannot trigger embedding."""
    fam = await make_family(dbsession)
    math = await make_exercise(dbsession, fam.family.id)
    service = RetellingService(dbsession, FakeEmbedder(dim=1536))
    assert await service.embed_exercise(Actor.system(), math.id) is False
    with pytest.raises(PermissionDenied):
        await service.embed_exercise(actor_for(fam.parent), math.id)


async def test_check_uses_stored_vectors_or_recomputes_after_a_model_change(
    dbsession: AsyncSession,
) -> None:
    """Stored source vectors are reused; another model recomputes them on the fly."""
    fam = await make_family(dbsession)
    exercise = await _retelling(dbsession, fam.family.id)
    await RetellingService(dbsession, FakeEmbedder(dim=1536)).embed_exercise(
        Actor.system(), exercise.id
    )
    store = EmbeddingStore(StaticSessionFactory(dbsession))  # type: ignore[arg-type]
    sub = SubmissionInput(
        assignment_id=exercise.id, exercise_id=exercise.id, transcript="Кот спал дома."
    )
    same = FakeEmbedder(dim=1536)
    result = await RetellingModule(embedder=same, store=store).check(exercise, sub)
    assert result.result == "needs_parent"
    assert [call[0] for call in same.calls] == ["Кот спал дома."]
    other = FakeEmbedder(dim=1536, model="another-model")
    await RetellingModule(embedder=other, store=store).check(exercise, sub)
    assert [call[0] for call in other.calls] == [TEXT, "Кот спал дома."]
    assert await store.load(exercise.id) is not None


async def test_store_returns_none_without_embeddings(dbsession: AsyncSession) -> None:
    """An exercise nobody embedded has no stored vectors."""
    fam = await make_family(dbsession)
    exercise = await _retelling(dbsession, fam.family.id)
    store = EmbeddingStore(StaticSessionFactory(dbsession))  # type: ignore[arg-type]
    assert await store.load(exercise.id) is None


async def test_editing_the_text_queues_a_new_embedding(dbsession: AsyncSession) -> None:
    """A parent's edit of the text dispatches the embedding job after commit."""
    fam = await make_family(dbsession)
    exercise = await _retelling(dbsession, fam.family.id)
    jobs = FakeJobDispatcher()
    service = ExerciseService(
        dbsession,
        FakeStorage(),
        build_default_registry(SubjectDeps(llm=FakeLLM())),
        jobs,
    )
    dto = await service.update(
        actor_for(fam.parent),
        exercise.id,
        ExerciseUpdate(body={"title": "Друзья", "text": TEXT + " Все были рады."}),
    )
    assert jobs.calls == []
    await run_after_commit(dbsession)
    assert jobs.calls == [(EMBED_JOB, (str(dto.id),), {})]
    await service.update(actor_for(fam.parent), exercise.id, ExerciseUpdate(level=4))
    await run_after_commit(dbsession)
    assert len(jobs.calls) == 1


async def test_reindex_queues_only_stale_exercises(dbsession: AsyncSession) -> None:
    """Exercises without vectors of the current model are queued for embedding."""
    fam = await make_family(dbsession)
    done = await _retelling(dbsession, fam.family.id)
    missing = await _retelling(dbsession, fam.family.id, "Второй текст. Совсем другой.")
    await make_exercise(dbsession, fam.family.id)
    jobs = FakeJobDispatcher()
    embedder = FakeEmbedder(dim=1536)
    service = RetellingService(dbsession, embedder, jobs)
    await service.embed_exercise(Actor.system(), done.id)
    assert await service.reindex(Actor.system()) == 1
    await run_after_commit(dbsession)
    assert jobs.calls == [("content.embed_retelling_text", (str(missing.id),), {})]
    jobs.calls.clear()
    switched = RetellingService(
        dbsession, FakeEmbedder(dim=1536, model="new-model"), jobs
    )
    assert await switched.reindex(Actor.system()) == 2
    await run_after_commit(dbsession)
    assert {call[1][0] for call in jobs.calls} == {str(done.id), str(missing.id)}
    with pytest.raises(PermissionDenied):
        await service.reindex(actor_for(fam.parent))

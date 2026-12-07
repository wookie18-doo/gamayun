import uuid

import pytest
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.exercise_query import ExerciseQuery
from app.db.sql.models.book import Book
from app.db.sql.models.enums import (
    BookStatus,
    BookVisibility,
    ExerciseOrigin,
    ExerciseStatus,
    Grade,
    Language,
    PageKind,
    Track,
)
from app.services.after_commit import run_after_commit
from app.services.content.exercise_service import EMBED_JOB, ExerciseService
from app.services.dto.exercise import ExerciseFilters, ExerciseUpdate
from app.services.errors import (
    ConflictError,
    NotFoundError,
    PermissionDenied,
    ValidationError,
)
from app.services.subjects.registry import SubjectDeps, build_default_registry
from tests.fakes import FakeJobDispatcher, FakeLLM, FakeStorage
from tests.integration.content_factories import (
    make_book,
    make_exercise,
    make_page,
    make_png,
    subject_id_of,
    task_type_id_of,
)
from tests.integration.family_factories import FamilyFixture, actor_for, make_family


def _service(session: AsyncSession) -> tuple[ExerciseService, FakeStorage]:
    storage = FakeStorage()
    registry = build_default_registry(SubjectDeps(llm=FakeLLM()))
    return ExerciseService(session, storage, registry), storage


async def _public_book(
    session: AsyncSession, fam: FamilyFixture, **overrides: object
) -> Book:
    return await make_book(
        session, fam.family.id, visibility=BookVisibility.PUBLIC, **overrides
    )


async def test_list_filters(dbsession: AsyncSession) -> None:
    """Every filter narrows the list; the text search is literal."""
    service, _ = _service(dbsession)
    fam = await make_family(dbsession)
    actor = actor_for(fam.parent)
    book1 = await make_book(dbsession, fam.family.id)
    book2 = await make_book(dbsession, fam.family.id)
    e1 = await make_exercise(
        dbsession, fam.family.id, book_id=book1.id, body={"question": "Apples"}
    )
    e2 = await make_exercise(
        dbsession,
        fam.family.id,
        book_id=book1.id,
        task_type_id=await task_type_id_of(dbsession, "expression"),
        grade=Grade.G2,
        status=ExerciseStatus.APPROVED,
        body={"expression": "3+4"},
    )
    e3 = await make_exercise(
        dbsession,
        fam.family.id,
        book_id=book2.id,
        grade=Grade.G2,
        language=Language.SL,
        track=Track.OLYMPIAD,
        status=ExerciseStatus.APPROVED,
        body={"question": "100% sure"},
    )

    async def ids(**kwargs: object) -> set[uuid.UUID]:
        found = await service.list(actor, ExerciseFilters(**kwargs))  # type: ignore[arg-type]
        return {e.id for e in found}

    assert await ids() == {e1.id, e2.id, e3.id}
    assert await ids(book_id=book1.id) == {e1.id, e2.id}
    assert await ids(status=ExerciseStatus.APPROVED) == {e2.id, e3.id}
    assert await ids(subject_code="math") == {e1.id, e2.id, e3.id}
    assert await ids(subject_code="spelling") == set()
    assert await ids(subject_code="nope") == set()
    assert await ids(task_type_code="expression") == {e2.id}
    assert await ids(grade=Grade.G2) == {e2.id, e3.id}
    assert await ids(track=Track.OLYMPIAD) == {e3.id}
    assert await ids(language=Language.SL) == {e3.id}
    assert await ids(q="apple") == {e1.id}
    assert await ids(q="%") == {e3.id}
    assert await ids(book_id=book1.id, grade=Grade.G2) == {e2.id}
    assert len(await service.list(actor, ExerciseFilters(limit=2))) == 2


async def test_list_dto_carries_codes_media_and_answer_flag(
    dbsession: AsyncSession,
) -> None:
    """DTOs show catalog codes, media keys and whether an answer is missing."""
    service, _ = _service(dbsession)
    fam = await make_family(dbsession)
    book = await make_book(dbsession, fam.family.id)
    flagged = await make_exercise(
        dbsession, fam.family.id, book_id=book.id, answer={"needs_answer": True}
    )
    await ExerciseQuery(dbsession).media.create(
        exercise_id=flagged.id, storage_key="fig.png", mime="image/png"
    )

    [dto] = await service.list(actor_for(fam.parent))

    assert (dto.subject_code, dto.task_type_code) == ("math", "numeric")
    assert dto.needs_answer is True
    assert dto.media == ["fig.png"]
    assert (await service.get(actor_for(fam.parent), flagged.id)).id == flagged.id


async def test_visibility_of_exercises_follows_the_book(
    dbsession: AsyncSession,
) -> None:
    """Other families see only approved exercises of public books."""
    service, _ = _service(dbsession)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    public = await _public_book(dbsession, mine)
    private = await make_book(dbsession, mine.family.id)
    approved = await make_exercise(
        dbsession, mine.family.id, book_id=public.id, status=ExerciseStatus.APPROVED
    )
    hidden = await make_exercise(dbsession, mine.family.id, book_id=public.id)
    await make_exercise(
        dbsession, mine.family.id, book_id=private.id, status=ExerciseStatus.APPROVED
    )

    seen = await service.list(actor_for(other.parent))

    assert [e.id for e in seen] == [approved.id]
    assert len(await service.list(actor_for(mine.parent))) == 3
    with pytest.raises(NotFoundError):
        await service.get(actor_for(other.parent), hidden.id)


async def test_update_in_place_for_own_exercise(dbsession: AsyncSession) -> None:
    """An own exercise is edited where it is and keeps its status."""
    service, _ = _service(dbsession)
    fam = await make_family(dbsession)
    book = await make_book(dbsession, fam.family.id)
    exercise = await make_exercise(dbsession, fam.family.id, book_id=book.id)

    dto = await service.update(
        actor_for(fam.parent),
        exercise.id,
        ExerciseUpdate(
            body={"question": "New question"},
            answer={"value": "12"},
            level=5,
            topic_code="logic",
            hints=["think"],
        ),
    )

    assert dto.id == exercise.id
    assert dto.status == ExerciseStatus.CANDIDATE
    assert dto.origin == ExerciseOrigin.BOOK
    assert dto.body == {"question": "New question"}
    assert dto.answer == {"value": "12"}
    assert (dto.level, dto.topic_code, dto.hints) == (5, "logic", ["think"])
    assert len(await service.list(actor_for(fam.parent))) == 1


async def test_update_rejects_invalid_values(dbsession: AsyncSession) -> None:
    """Bodies, answers, topics and nulls are validated."""
    service, _ = _service(dbsession)
    fam = await make_family(dbsession)
    actor = actor_for(fam.parent)
    exercise = await make_exercise(dbsession, fam.family.id)

    for changes in (
        ExerciseUpdate(body={"wrong": 1}),
        ExerciseUpdate(answer={"value": "abc"}),
        ExerciseUpdate(answer={}),
        ExerciseUpdate(topic_code="nope"),
        ExerciseUpdate(hints=None),
    ):
        with pytest.raises(ValidationError):
            await service.update(actor, exercise.id, changes)

    dto = await service.update(
        actor, exercise.id, ExerciseUpdate(answer={"needs_answer": True})
    )
    assert dto.needs_answer is True
    cleared = await service.update(actor, exercise.id, ExerciseUpdate(topic_code=None))
    assert cleared.topic_code is None


async def test_update_of_foreign_public_exercise_makes_an_edited_copy(
    dbsession: AsyncSession,
) -> None:
    """Editing another family's public exercise copies it for the editor."""
    service, storage = _service(dbsession)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await _public_book(dbsession, mine)
    source = await make_exercise(
        dbsession, mine.family.id, book_id=book.id, status=ExerciseStatus.APPROVED
    )
    await ExerciseQuery(dbsession).media.create(
        exercise_id=source.id, storage_key="figures/src.png", mime="image/png"
    )
    await storage.put("figures/src.png", b"png", "image/png")

    dto = await service.update(
        actor_for(other.parent), source.id, ExerciseUpdate(body={"question": "Mine"})
    )

    assert dto.id != source.id
    assert dto.family_id == other.family.id
    assert dto.origin == ExerciseOrigin.EDITED
    assert dto.status == ExerciseStatus.CANDIDATE
    assert dto.parent_exercise_id == source.id
    assert dto.book_id == book.id
    assert dto.body == {"question": "Mine"}
    assert dto.answer == {"value": "4"}
    assert len(dto.media) == 1
    assert dto.media[0] != "figures/src.png"
    assert storage.objects[dto.media[0]] == b"png"
    await dbsession.refresh(source)
    assert source.body == {"question": "Q"}
    assert source.family_id == mine.family.id


async def test_edited_copy_stays_private_to_its_family(
    dbsession: AsyncSession,
) -> None:
    """The book owner never sees the copy, even after it is approved."""
    service, _ = _service(dbsession)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await _public_book(dbsession, mine)
    source = await make_exercise(
        dbsession, mine.family.id, book_id=book.id, status=ExerciseStatus.APPROVED
    )
    copy = await service.update(
        actor_for(other.parent), source.id, ExerciseUpdate(level=7)
    )
    await service.bulk_approve(actor_for(other.parent), [copy.id])
    filters = ExerciseFilters(book_id=book.id)

    mine_seen = await service.list(actor_for(mine.parent), filters)
    other_seen = await service.list(actor_for(other.parent), filters)

    assert [e.id for e in mine_seen] == [source.id]
    assert {e.id for e in other_seen} == {source.id, copy.id}


async def test_update_is_denied_without_access(dbsession: AsyncSession) -> None:
    """Invisible exercises are not found; children have no content access."""
    service, _ = _service(dbsession)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    private = await make_book(dbsession, mine.family.id)
    public = await _public_book(dbsession, mine)
    in_private = await make_exercise(dbsession, mine.family.id, book_id=private.id)
    candidate = await make_exercise(dbsession, mine.family.id, book_id=public.id)
    change = ExerciseUpdate(level=3)

    for exercise_id in (in_private.id, candidate.id, uuid.uuid4()):
        with pytest.raises(NotFoundError):
            await service.update(actor_for(other.parent), exercise_id, change)
    with pytest.raises(PermissionDenied):
        await service.update(actor_for(mine.child), in_private.id, change)
    with pytest.raises(PermissionDenied):
        await service.list(actor_for(mine.child))


async def test_bulk_approve_is_scoped_to_the_family(
    dbsession: AsyncSession,
) -> None:
    """Only own candidates are approved; foreign ids fail the whole call."""
    service, _ = _service(dbsession)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await _public_book(dbsession, mine)
    first = await make_exercise(dbsession, mine.family.id, book_id=book.id)
    second = await make_exercise(dbsession, mine.family.id, book_id=book.id)
    foreign = await make_exercise(dbsession, other.family.id)

    with pytest.raises(NotFoundError):
        await service.bulk_approve(actor_for(mine.parent), [first.id, foreign.id])
    with pytest.raises(NotFoundError):
        await service.bulk_approve(actor_for(other.parent), [first.id])
    with pytest.raises(PermissionDenied):
        await service.bulk_approve(actor_for(mine.child), [first.id])
    assert first.status == ExerciseStatus.CANDIDATE
    assert foreign.status == ExerciseStatus.CANDIDATE

    done = await service.bulk_approve(actor_for(mine.parent), [first.id, second.id])

    assert {e.status for e in done} == {ExerciseStatus.APPROVED}
    assert first.status == second.status == ExerciseStatus.APPROVED
    assert foreign.status == ExerciseStatus.CANDIDATE


async def test_bulk_approve_requires_answers(dbsession: AsyncSession) -> None:
    """Cards without an answer cannot be approved; approved ones are kept."""
    service, _ = _service(dbsession)
    fam = await make_family(dbsession)
    actor = actor_for(fam.parent)
    flagged = await make_exercise(
        dbsession, fam.family.id, answer={"needs_answer": True}
    )
    missing = await make_exercise(dbsession, fam.family.id, answer=None)
    approved = await make_exercise(
        dbsession, fam.family.id, status=ExerciseStatus.APPROVED
    )

    for bad in (flagged, missing):
        with pytest.raises(ValidationError):
            await service.bulk_approve(actor, [bad.id])
    assert [e.id for e in await service.bulk_approve(actor, [approved.id])] == [
        approved.id
    ]
    assert await service.bulk_approve(actor, []) == []


async def test_book_becomes_ready_when_every_candidate_is_resolved(
    dbsession: AsyncSession,
) -> None:
    """Approving and rejecting the last candidates finishes the book."""
    service, _ = _service(dbsession)
    fam = await make_family(dbsession)
    actor = actor_for(fam.parent)
    book = await make_book(dbsession, fam.family.id, status=BookStatus.IMPORTING)
    await make_page(dbsession, book.id, 1, kind=PageKind.EXERCISES)
    first = await make_exercise(dbsession, fam.family.id, book_id=book.id)
    second = await make_exercise(dbsession, fam.family.id, book_id=book.id)

    await service.bulk_approve(actor, [first.id])
    assert book.status == BookStatus.IMPORTING
    await service.reject(actor, [second.id])

    assert second.status == ExerciseStatus.REJECTED
    assert book.status == BookStatus.READY


async def test_book_with_pending_pages_is_not_ready(dbsession: AsyncSession) -> None:
    """A book still being extracted stays importing after approvals."""
    service, _ = _service(dbsession)
    fam = await make_family(dbsession)
    book = await make_book(dbsession, fam.family.id, status=BookStatus.IMPORTING)
    await make_page(dbsession, book.id, 1, kind=PageKind.EXERCISES)
    await make_page(dbsession, book.id, 2)
    only = await make_exercise(dbsession, fam.family.id, book_id=book.id)

    await service.bulk_approve(actor_for(fam.parent), [only.id])

    assert book.status == BookStatus.IMPORTING


async def test_reject_scoping_and_conflicts(dbsession: AsyncSession) -> None:
    """Rejection is family-scoped and refuses approved exercises."""
    service, _ = _service(dbsession)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    candidate = await make_exercise(dbsession, mine.family.id)
    approved = await make_exercise(
        dbsession, mine.family.id, status=ExerciseStatus.APPROVED
    )

    with pytest.raises(NotFoundError):
        await service.reject(actor_for(other.parent), [candidate.id])
    with pytest.raises(ConflictError):
        await service.reject(actor_for(mine.parent), [approved.id])
    await service.reject(actor_for(mine.parent), [candidate.id])

    assert candidate.status == ExerciseStatus.REJECTED


async def test_delete_removes_candidate_and_its_files_after_commit(
    dbsession: AsyncSession,
) -> None:
    """Deleting a candidate drops the row now and the picture after commit."""
    service, storage = _service(dbsession)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await _public_book(dbsession, mine)
    candidate = await make_exercise(dbsession, mine.family.id, book_id=book.id)
    approved = await make_exercise(
        dbsession, mine.family.id, book_id=book.id, status=ExerciseStatus.APPROVED
    )
    await ExerciseQuery(dbsession).media.create(
        exercise_id=candidate.id, storage_key="figures/c.png", mime="image/png"
    )
    await storage.put("figures/c.png", b"x", "image/png")

    with pytest.raises(ConflictError):
        await service.delete(actor_for(mine.parent), approved.id)
    with pytest.raises(PermissionDenied):
        await service.delete(actor_for(other.parent), approved.id)
    with pytest.raises(NotFoundError):
        await service.delete(actor_for(other.parent), candidate.id)
    await service.delete(actor_for(mine.parent), candidate.id)

    assert await ExerciseQuery(dbsession).get(candidate.id) is None
    assert await storage.exists("figures/c.png")
    await run_after_commit(dbsession)
    assert not await storage.exists("figures/c.png")


async def test_update_changes_the_task_type(dbsession: AsyncSession) -> None:
    """A candidate moves to another type of its subject with a fitting body."""
    service, _ = _service(dbsession)
    fam = await make_family(dbsession)
    exercise = await make_exercise(dbsession, fam.family.id)

    dto = await service.update(
        actor_for(fam.parent),
        exercise.id,
        ExerciseUpdate(
            task_type_code="logic",
            body={"question": "Расставь знаки"},
            answer={"text": "1+2+3+4-5"},
        ),
    )

    assert dto.id == exercise.id
    assert dto.task_type_code == "logic"
    assert dto.body == {"question": "Расставь знаки"}
    assert dto.answer == {"text": "1+2+3+4-5"}
    assert dto.needs_answer is False


async def test_retype_without_an_answer_asks_for_one(dbsession: AsyncSession) -> None:
    """The old answer fits the old type, so it is replaced by the placeholder."""
    service, _ = _service(dbsession)
    fam = await make_family(dbsession)
    exercise = await make_exercise(dbsession, fam.family.id)

    dto = await service.update(
        actor_for(fam.parent),
        exercise.id,
        ExerciseUpdate(task_type_code="logic", body={"question": "Q"}),
    )

    assert dto.task_type_code == "logic"
    assert dto.needs_answer is True


async def test_retype_is_validated(dbsession: AsyncSession) -> None:
    """A body is required, and type, body and answer must fit each other."""
    service, _ = _service(dbsession)
    fam = await make_family(dbsession)
    actor = actor_for(fam.parent)
    exercise = await make_exercise(dbsession, fam.family.id)

    for changes in (
        ExerciseUpdate(task_type_code="logic"),
        ExerciseUpdate(task_type_code="anagram", body={"letters": "aelpp"}),
        ExerciseUpdate(task_type_code="nope", body={"question": "Q"}),
        ExerciseUpdate(task_type_code="logic", body={"wrong": 1}),
        ExerciseUpdate(
            task_type_code="expression",
            body={"expression": "1+1"},
            answer={"text": "2"},
        ),
    ):
        with pytest.raises(ValidationError):
            await service.update(actor, exercise.id, changes)

    unchanged = await service.get(actor, exercise.id)
    assert unchanged.task_type_code == "numeric"


async def test_only_a_candidate_can_change_its_type(dbsession: AsyncSession) -> None:
    """An approved exercise may already be assigned, so its type is fixed."""
    service, _ = _service(dbsession)
    fam = await make_family(dbsession)
    exercise = await make_exercise(
        dbsession, fam.family.id, status=ExerciseStatus.APPROVED
    )

    with pytest.raises(ConflictError):
        await service.update(
            actor_for(fam.parent),
            exercise.id,
            ExerciseUpdate(
                task_type_code="logic",
                body={"question": "Q"},
                answer={"text": "a"},
            ),
        )


async def test_retype_of_a_foreign_public_exercise_edits_a_copy(
    dbsession: AsyncSession,
) -> None:
    """The copy takes the new type; the source keeps its own."""
    service, _ = _service(dbsession)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await _public_book(dbsession, mine)
    source = await make_exercise(
        dbsession, mine.family.id, book_id=book.id, status=ExerciseStatus.APPROVED
    )

    dto = await service.update(
        actor_for(other.parent),
        source.id,
        ExerciseUpdate(
            task_type_code="logic", body={"question": "Q"}, answer={"text": "a"}
        ),
    )

    assert dto.id != source.id
    assert dto.task_type_code == "logic"
    await dbsession.refresh(source)
    assert source.task_type_id == await task_type_id_of(dbsession, "numeric")


async def _with_media(
    session: AsyncSession, storage: FakeStorage, exercise_id: uuid.UUID, *keys: str
) -> None:
    for position, key in enumerate(keys):
        await storage.put(key, b"old", "image/png")
        await ExerciseQuery(session).media.create(
            exercise_id=exercise_id, position=position, storage_key=key, mime="image/png"
        )


async def test_replace_media_swaps_the_pictures_and_drops_unused_files(
    dbsession: AsyncSession,
) -> None:
    """New pictures keep their order; old files go once the change is committed."""
    service, storage = _service(dbsession)
    fam = await make_family(dbsession)
    exercise = await make_exercise(dbsession, fam.family.id)
    await _with_media(dbsession, storage, exercise.id, "old/0.png", "old/1.png")
    first, second = make_png(10, 10), make_png(20, 20)

    dto = await service.replace_media(
        actor_for(fam.parent), exercise.id, [first, second]
    )

    assert dto.id == exercise.id
    assert len(dto.media) == 2
    assert [storage.objects[key] for key in dto.media] == [first, second]
    assert {storage.content_types[key] for key in dto.media} == {"image/png"}
    assert all(f"/{exercise.id}/" in key for key in dto.media)
    assert await storage.exists("old/0.png")
    await run_after_commit(dbsession)
    assert not await storage.exists("old/0.png")
    assert not await storage.exists("old/1.png")
    assert all([await storage.exists(key) for key in dto.media])


async def test_replace_media_keeps_a_file_another_exercise_still_uses(
    dbsession: AsyncSession,
) -> None:
    """A storage key shared with another exercise is not deleted."""
    service, storage = _service(dbsession)
    fam = await make_family(dbsession)
    mine = await make_exercise(dbsession, fam.family.id)
    other = await make_exercise(dbsession, fam.family.id)
    await _with_media(dbsession, storage, mine.id, "shared/0.png")
    await ExerciseQuery(dbsession).media.create(
        exercise_id=other.id, position=0, storage_key="shared/0.png", mime="image/png"
    )

    await service.replace_media(actor_for(fam.parent), mine.id, [make_png()])
    await run_after_commit(dbsession)

    assert await storage.exists("shared/0.png")


async def test_replace_media_is_limited_to_candidates(dbsession: AsyncSession) -> None:
    """An approved exercise may be assigned already, so its pictures are fixed."""
    service, storage = _service(dbsession)
    fam = await make_family(dbsession)
    exercise = await make_exercise(
        dbsession, fam.family.id, status=ExerciseStatus.APPROVED
    )
    await _with_media(dbsession, storage, exercise.id, "old/0.png")

    with pytest.raises(ConflictError):
        await service.replace_media(actor_for(fam.parent), exercise.id, [make_png()])

    assert [m.storage_key for m in await ExerciseQuery(dbsession).media.list_by_exercises([exercise.id])] == ["old/0.png"]


async def test_replace_media_rejects_bad_uploads_and_changes_nothing(
    dbsession: AsyncSession,
) -> None:
    """Not an image, or too many files: validation error, old pictures stay."""
    service, storage = _service(dbsession)
    fam = await make_family(dbsession)
    exercise = await make_exercise(dbsession, fam.family.id)
    await _with_media(dbsession, storage, exercise.id, "old/0.png")

    for files in ([b"not an image"], [make_png()] * 6):
        with pytest.raises(ValidationError):
            await service.replace_media(actor_for(fam.parent), exercise.id, files)

    keys = [m.storage_key for m in await ExerciseQuery(dbsession).media.list_by_exercises([exercise.id])]
    assert keys == ["old/0.png"]


async def test_replace_media_of_a_foreign_public_exercise_edits_a_copy(
    dbsession: AsyncSession,
) -> None:
    """The editor gets a private copy with the new picture; the source is intact."""
    service, storage = _service(dbsession)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await _public_book(dbsession, mine)
    source = await make_exercise(
        dbsession, mine.family.id, book_id=book.id, status=ExerciseStatus.APPROVED
    )
    await _with_media(dbsession, storage, source.id, "figures/src.png")
    picture = make_png(30, 30)

    dto = await service.replace_media(actor_for(other.parent), source.id, [picture])

    assert dto.id != source.id
    assert dto.family_id == other.family.id
    assert dto.origin == ExerciseOrigin.EDITED
    assert [storage.objects[key] for key in dto.media] == [picture]
    source_media = await ExerciseQuery(dbsession).media.list_by_exercises([source.id])
    assert [m.storage_key for m in source_media] == ["figures/src.png"]
    await run_after_commit(dbsession)
    assert await storage.exists("figures/src.png")


async def test_clear_media_removes_the_pictures_and_their_files(
    dbsession: AsyncSession,
) -> None:
    """The rows go at once; the files go after the commit."""
    service, storage = _service(dbsession)
    fam = await make_family(dbsession)
    exercise = await make_exercise(dbsession, fam.family.id)
    await _with_media(dbsession, storage, exercise.id, "old/0.png", "old/1.png")

    dto = await service.clear_media(actor_for(fam.parent), exercise.id)

    assert dto.id == exercise.id
    assert dto.media == []
    assert await storage.exists("old/0.png")
    await run_after_commit(dbsession)
    assert not await storage.exists("old/0.png")
    assert not await storage.exists("old/1.png")


async def test_clear_media_is_limited_to_candidates(dbsession: AsyncSession) -> None:
    """An approved exercise keeps its pictures."""
    service, storage = _service(dbsession)
    fam = await make_family(dbsession)
    exercise = await make_exercise(
        dbsession, fam.family.id, status=ExerciseStatus.APPROVED
    )
    await _with_media(dbsession, storage, exercise.id, "old/0.png")

    with pytest.raises(ConflictError):
        await service.clear_media(actor_for(fam.parent), exercise.id)

    rows = await ExerciseQuery(dbsession).media.list_by_exercises([exercise.id])
    assert [m.storage_key for m in rows] == ["old/0.png"]


async def test_clear_media_of_a_foreign_public_exercise_edits_a_copy(
    dbsession: AsyncSession,
) -> None:
    """The editor's copy loses the picture; the owner's exercise keeps it."""
    service, storage = _service(dbsession)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await _public_book(dbsession, mine)
    source = await make_exercise(
        dbsession, mine.family.id, book_id=book.id, status=ExerciseStatus.APPROVED
    )
    await _with_media(dbsession, storage, source.id, "figures/src.png")

    dto = await service.clear_media(actor_for(other.parent), source.id)

    assert dto.id != source.id
    assert dto.media == []
    assert dto.origin == ExerciseOrigin.EDITED
    source_media = await ExerciseQuery(dbsession).media.list_by_exercises([source.id])
    assert [m.storage_key for m in source_media] == ["figures/src.png"]
    await run_after_commit(dbsession)
    assert await storage.exists("figures/src.png")


async def test_media_copy_of_a_foreign_retelling_exercise_is_embedded(
    dbsession: AsyncSession,
) -> None:
    """The copy has no embeddings yet, so the media routes queue the embed job."""
    storage = FakeStorage()
    jobs = FakeJobDispatcher()
    registry = build_default_registry(SubjectDeps(llm=FakeLLM()))
    service = ExerciseService(dbsession, storage, registry, jobs)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await _public_book(dbsession, mine)
    source = await make_exercise(
        dbsession,
        mine.family.id,
        book_id=book.id,
        status=ExerciseStatus.APPROVED,
        subject_id=await subject_id_of(dbsession, "retelling"),
        task_type_id=await task_type_id_of(dbsession, "retell"),
        body={"text": "Жила-была лиса, и была у неё хитрая лисичка."},
        answer=None,
    )

    for change in (
        service.replace_media(actor_for(other.parent), source.id, [make_png()]),
        service.clear_media(actor_for(other.parent), source.id),
    ):
        dto = await change
        await run_after_commit(dbsession)
        assert (EMBED_JOB, (str(dto.id),), {}) in jobs.calls


async def test_a_rejected_exercise_can_be_corrected_and_approved(
    dbsession: AsyncSession,
) -> None:
    """Edit a rejected exercise, then approve it; it needs an answer like any."""
    service, _ = _service(dbsession)
    fam = await make_family(dbsession)
    actor = actor_for(fam.parent)
    rejected = await make_exercise(
        dbsession,
        fam.family.id,
        status=ExerciseStatus.REJECTED,
        answer={"needs_answer": True},
    )

    with pytest.raises(ValidationError):
        await service.bulk_approve(actor, [rejected.id])
    edited = await service.update(
        actor,
        rejected.id,
        ExerciseUpdate(body={"question": "Fixed question"}, answer={"value": "7"}),
    )
    assert edited.status == ExerciseStatus.REJECTED
    approved = await service.bulk_approve(actor, [rejected.id])

    assert [e.status for e in approved] == [ExerciseStatus.APPROVED]
    assert approved[0].body == {"question": "Fixed question"}
    assert approved[0].answer == {"value": "7"}


async def test_a_rejected_exercise_can_change_type_and_pictures(
    dbsession: AsyncSession,
) -> None:
    """Corrections of a rejected exercise include its type and its pictures."""
    service, storage = _service(dbsession)
    fam = await make_family(dbsession)
    actor = actor_for(fam.parent)
    rejected = await make_exercise(
        dbsession, fam.family.id, status=ExerciseStatus.REJECTED
    )
    await _with_media(dbsession, storage, rejected.id, "old/0.png")

    retyped = await service.update(
        actor,
        rejected.id,
        ExerciseUpdate(
            task_type_code="logic", body={"question": "Q"}, answer={"text": "a"}
        ),
    )
    replaced = await service.replace_media(actor, rejected.id, [make_png()])
    cleared = await service.clear_media(actor, rejected.id)

    assert retyped.task_type_code == "logic"
    assert len(replaced.media) == 1
    assert cleared.media == []
    assert cleared.status == ExerciseStatus.REJECTED


async def _answer_picture(
    session: AsyncSession, storage: FakeStorage, exercise_id: uuid.UUID, key: str
) -> None:
    await storage.put(key, b"old", "image/png")
    await ExerciseQuery(session).media.create(
        exercise_id=exercise_id,
        position=0,
        storage_key=key,
        mime="image/png",
        is_answer=True,
    )


async def test_answer_pictures_are_stored_apart_from_the_condition(
    dbsession: AsyncSession,
) -> None:
    """The answer picture goes to its own list and satisfies the answer rule."""
    service, storage = _service(dbsession)
    fam = await make_family(dbsession)
    exercise = await make_exercise(
        dbsession, fam.family.id, answer={"needs_answer": True}
    )
    await _with_media(dbsession, storage, exercise.id, "cond/0.png")
    picture = make_png(40, 40)

    dto = await service.replace_answer_media(
        actor_for(fam.parent), exercise.id, [picture]
    )

    assert dto.media == ["cond/0.png"]
    assert [storage.objects[key] for key in dto.answer_media] == [picture]
    assert all("answer-" in key for key in dto.answer_media)
    assert dto.needs_answer is False


async def test_each_picture_editor_leaves_the_other_kind_alone(
    dbsession: AsyncSession,
) -> None:
    """Replacing or clearing one kind never touches the other."""
    service, storage = _service(dbsession)
    fam = await make_family(dbsession)
    actor = actor_for(fam.parent)
    exercise = await make_exercise(dbsession, fam.family.id)
    await _with_media(dbsession, storage, exercise.id, "cond/0.png")
    await _answer_picture(dbsession, storage, exercise.id, "ans/0.png")

    replaced = await service.replace_media(actor, exercise.id, [make_png()])
    assert replaced.answer_media == ["ans/0.png"]
    cleared = await service.clear_media(actor, exercise.id)
    assert cleared.media == []
    assert cleared.answer_media == ["ans/0.png"]
    again = await service.replace_media(actor, exercise.id, [make_png()])
    gone = await service.clear_answer_media(actor, exercise.id)

    assert gone.answer_media == []
    assert gone.media == again.media
    await run_after_commit(dbsession)
    assert not await storage.exists("ans/0.png")


async def test_an_answer_picture_lets_a_candidate_be_approved(
    dbsession: AsyncSession,
) -> None:
    """A drawing task has no text answer; its picture is the answer."""
    service, storage = _service(dbsession)
    fam = await make_family(dbsession)
    actor = actor_for(fam.parent)
    exercise = await make_exercise(
        dbsession, fam.family.id, answer={"needs_answer": True}
    )

    with pytest.raises(ValidationError):
        await service.bulk_approve(actor, [exercise.id])
    await _answer_picture(dbsession, storage, exercise.id, "ans/0.png")
    approved = await service.bulk_approve(actor, [exercise.id])

    assert [e.status for e in approved] == [ExerciseStatus.APPROVED]


async def test_answer_pictures_follow_the_media_rules(
    dbsession: AsyncSession,
) -> None:
    """Approved exercises are fixed; bad uploads change nothing."""
    service, storage = _service(dbsession)
    fam = await make_family(dbsession)
    actor = actor_for(fam.parent)
    approved = await make_exercise(
        dbsession, fam.family.id, status=ExerciseStatus.APPROVED
    )
    candidate = await make_exercise(dbsession, fam.family.id)
    await _answer_picture(dbsession, storage, candidate.id, "ans/0.png")

    with pytest.raises(ConflictError):
        await service.replace_answer_media(actor, approved.id, [make_png()])
    with pytest.raises(ConflictError):
        await service.clear_answer_media(actor, approved.id)
    for files in ([b"not an image"], [make_png()] * 6):
        with pytest.raises(ValidationError):
            await service.replace_answer_media(actor, candidate.id, files)

    rows = await ExerciseQuery(dbsession).media.list_by_exercises(
        [candidate.id], answer=True
    )
    assert [m.storage_key for m in rows] == ["ans/0.png"]


async def test_a_copy_keeps_each_picture_in_its_own_role(
    dbsession: AsyncSession,
) -> None:
    """Condition and answer pictures at the same position get different keys."""
    service, storage = _service(dbsession)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await _public_book(dbsession, mine)
    source = await make_exercise(
        dbsession, mine.family.id, book_id=book.id, status=ExerciseStatus.APPROVED
    )
    await _with_media(dbsession, storage, source.id, "cond/0.png")
    await _answer_picture(dbsession, storage, source.id, "ans/0.png")

    copy = await service.update(
        actor_for(other.parent), source.id, ExerciseUpdate(level=7)
    )

    assert len(copy.media) == 1
    assert len(copy.answer_media) == 1
    assert copy.media != copy.answer_media
    assert storage.objects[copy.answer_media[0]] == b"old"


async def test_several_required_answers_are_stored_for_the_numeric_like_types(
    dbsession: AsyncSession,
) -> None:
    """expression, geometry and combinatorics take items; numeric does not."""
    service, _ = _service(dbsession)
    fam = await make_family(dbsession)
    actor = actor_for(fam.parent)
    exercise = await make_exercise(dbsession, fam.family.id)

    with pytest.raises(ValidationError):
        await service.update(actor, exercise.id, ExerciseUpdate(answer={"items": ["1"]}))
    for code, body, answer in (
        ("expression", {"expression": "x * x = 9"}, {"items": ["3", "-3"]}),
        ("geometry", {"question": "Q"}, {"items": ["12", "15"], "unit": "см"}),
        ("combinatorics", {"question": "Q"}, {"items": [6, 12]}),
    ):
        dto = await service.update(
            actor,
            exercise.id,
            ExerciseUpdate(task_type_code=code, body=body, answer=answer),
        )
        assert dto.task_type_code == code
        assert dto.answer == answer
        assert dto.needs_answer is False

    with pytest.raises(ValidationError):
        await service.update(
            actor, exercise.id, ExerciseUpdate(answer={"value": 6, "items": [6]})
        )


async def test_an_expression_exercise_accepts_a_text_answer(
    dbsession: AsyncSession,
) -> None:
    """Prose puzzles filed as expressions get a text answer for the parent."""
    service, _ = _service(dbsession)
    fam = await make_family(dbsession)
    actor = actor_for(fam.parent)
    expression = await make_exercise(
        dbsession,
        fam.family.id,
        task_type_id=await task_type_id_of(dbsession, "expression"),
        body={"expression": "Which record is an equation? Solve it."},
        answer={"value": "1"},
    )
    numeric = await make_exercise(dbsession, fam.family.id)

    dto = await service.update(
        actor, expression.id, ExerciseUpdate(answer={"value": "x+12=40; x=28"})
    )

    assert dto.answer == {"value": "x+12=40; x=28"}
    assert dto.needs_answer is False
    with pytest.raises(ValidationError):
        await service.update(
            actor, numeric.id, ExerciseUpdate(answer={"value": "x+12=40; x=28"})
        )


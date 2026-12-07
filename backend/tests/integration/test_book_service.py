import uuid
from typing import Any

import pytest
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.book_query import BookQuery
from app.dal.exercise_query import ExerciseQuery
from app.db.sql.models.book import Book
from app.db.sql.models.enums import (
    BookStatus,
    BookVisibility,
    ExerciseStatus,
    Grade,
    Language,
    PageKind,
    Track,
)
from app.services.after_commit import run_after_commit
from app.services.content.book_service import BookService
from app.services.dto.book import BookDTO, BookScope
from app.services.errors import NotFoundError, PermissionDenied, ValidationError
from app.services.permissions import Role as RoleCode
from tests.fakes import FakeJobDispatcher, FakeStorage
from tests.integration.content_factories import (
    PDF_BYTES,
    make_book,
    make_exercise,
    make_page,
)
from tests.integration.family_factories import FamilyFixture, actor_for, make_family


def _service(
    session: AsyncSession,
) -> tuple[BookService, FakeStorage, FakeJobDispatcher]:
    storage = FakeStorage()
    jobs = FakeJobDispatcher()
    return BookService(session, storage, jobs), storage, jobs


async def _upload(
    service: BookService, fam: FamilyFixture, role: RoleCode = RoleCode.PARENT
) -> BookDTO:
    return await service.upload(
        actor_for(fam.by_role(role)),
        PDF_BYTES,
        "book.pdf",
        title="Math 1",
        subject_code="math",
        grade=Grade.G1,
        track=Track.REGULAR,
        language=Language.RU,
        author="Author",
    )


@pytest.mark.parametrize("role", [RoleCode.OWNER, RoleCode.PARENT])
async def test_parents_upload_and_job_is_dispatched_after_commit(
    dbsession: AsyncSession, role: RoleCode
) -> None:
    """Owner and parent can upload; the import job waits for the commit."""
    service, storage, jobs = _service(dbsession)
    fam = await make_family(dbsession)

    book = await _upload(service, fam, role)

    assert book.status == BookStatus.UPLOADED
    assert book.family_id == fam.family.id
    assert book.uploaded_by == fam.by_role(role).id
    assert book.subject_code == "math"
    assert book.visibility == BookVisibility.FAMILY
    row = await BookQuery(dbsession).get(book.id)
    assert row is not None
    assert storage.objects[row.file_key] == PDF_BYTES
    assert jobs.calls == []

    await run_after_commit(dbsession)

    assert jobs.calls == [("content.import_book", (str(book.id),), {})]


async def test_child_cannot_upload(dbsession: AsyncSession) -> None:
    """A child has no content:manage: nothing is stored or queued."""
    service, storage, jobs = _service(dbsession)
    fam = await make_family(dbsession)

    with pytest.raises(PermissionDenied):
        await _upload(service, fam, RoleCode.CHILD)
    await run_after_commit(dbsession)

    assert storage.objects == {}
    assert jobs.calls == []


async def test_upload_validates_input(dbsession: AsyncSession) -> None:
    """Unsupported files, unknown subjects and blank titles are rejected."""
    service, storage, _ = _service(dbsession)
    actor = actor_for((await make_family(dbsession)).parent)
    kwargs: dict[str, Any] = {
        "grade": Grade.G1,
        "track": Track.REGULAR,
        "language": Language.RU,
    }

    with pytest.raises(ValidationError):
        await service.upload(
            actor, b"not a book", "a.txt", title="T", subject_code="math", **kwargs
        )
    with pytest.raises(ValidationError):
        await service.upload(
            actor, PDF_BYTES, "a.pdf", title="T", subject_code="nope", **kwargs
        )
    with pytest.raises(ValidationError):
        await service.upload(
            actor, PDF_BYTES, "a.pdf", title="  ", subject_code="math", **kwargs
        )

    assert storage.objects == {}


async def test_foreign_family_does_not_see_family_book(
    dbsession: AsyncSession,
) -> None:
    """A family book is invisible to other families, by id and in lists."""
    service, _, _ = _service(dbsession)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await _upload(service, mine)

    assert [b.id for b in await service.list(actor_for(mine.parent))] == [book.id]
    assert await service.list(actor_for(other.parent)) == []
    with pytest.raises(NotFoundError):
        await service.get(actor_for(other.parent), book.id)
    with pytest.raises(NotFoundError):
        await service.get_page(actor_for(other.parent), book.id, 1)


async def test_public_book_is_visible_to_other_families(
    dbsession: AsyncSession,
) -> None:
    """Public books are readable by everyone and follow the list scope."""
    service, _, _ = _service(dbsession)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await _upload(service, mine)
    await service.set_visibility(actor_for(mine.parent), book.id, BookVisibility.PUBLIC)
    viewer = actor_for(other.parent)

    assert (await service.get(viewer, book.id)).id == book.id
    assert [b.id for b in await service.list(viewer, BookScope.PUBLIC)] == [book.id]
    assert [b.id for b in await service.list(viewer, BookScope.ALL)] == [book.id]
    assert await service.list(viewer, BookScope.FAMILY) == []
    assert [
        b.id for b in await service.list(actor_for(mine.parent), BookScope.FAMILY)
    ] == [book.id]

    await service.set_visibility(actor_for(mine.parent), book.id, BookVisibility.FAMILY)
    with pytest.raises(NotFoundError):
        await service.get(viewer, book.id)


async def test_list_filters_by_grade_track_and_language(
    dbsession: AsyncSession,
) -> None:
    """Grade, track and language narrow the listing."""
    service, _, _ = _service(dbsession)
    fam = await make_family(dbsession)
    actor = actor_for(fam.parent)
    await make_book(dbsession, fam.family.id, title="a")
    await make_book(
        dbsession, fam.family.id, title="b", grade=Grade.G2, track=Track.OLYMPIAD
    )
    await make_book(dbsession, fam.family.id, title="c", language=Language.SL)

    assert {b.title for b in await service.list(actor, grade=Grade.G2)} == {"b"}
    assert {b.title for b in await service.list(actor, track=Track.OLYMPIAD)} == {"b"}
    assert {b.title for b in await service.list(actor, language=Language.SL)} == {"c"}
    assert {b.title for b in await service.list(actor)} == {"a", "b", "c"}


async def test_set_visibility_only_for_owner_family_parents(
    dbsession: AsyncSession,
) -> None:
    """Other families and children cannot change visibility."""
    service, _, _ = _service(dbsession)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await _upload(service, mine)

    with pytest.raises(NotFoundError):
        await service.set_visibility(
            actor_for(other.owner), book.id, BookVisibility.PUBLIC
        )
    with pytest.raises(PermissionDenied):
        await service.set_visibility(
            actor_for(mine.child), book.id, BookVisibility.PUBLIC
        )
    await service.set_visibility(actor_for(mine.owner), book.id, BookVisibility.PUBLIC)
    with pytest.raises(PermissionDenied):
        await service.set_visibility(
            actor_for(other.owner), book.id, BookVisibility.FAMILY
        )

    assert (await service.get(actor_for(mine.parent), book.id)).visibility == (
        BookVisibility.PUBLIC
    )


async def test_update_changes_metadata_for_owner_only(
    dbsession: AsyncSession,
) -> None:
    """Metadata edits apply for the owner family and are denied to others."""
    service, _, _ = _service(dbsession)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await _upload(service, mine)

    updated = await service.update(
        actor_for(mine.parent),
        book.id,
        title=" New ",
        author=" ",
        grade=Grade.G3,
        language=Language.SL,
    )

    assert (updated.title, updated.author) == ("New", None)
    assert (updated.grade, updated.language) == (Grade.G3, Language.SL)
    assert updated.track == Track.REGULAR
    with pytest.raises(ValidationError):
        await service.update(actor_for(mine.parent), book.id, title="")
    await service.set_visibility(actor_for(mine.parent), book.id, BookVisibility.PUBLIC)
    with pytest.raises(PermissionDenied):
        await service.update(actor_for(other.parent), book.id, title="Hack")


async def test_delete_removes_files_after_commit_and_keeps_approved(
    dbsession: AsyncSession,
) -> None:
    """Delete drops the book, pages and candidates, and their files."""
    service, storage, _ = _service(dbsession)
    fam = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await _upload(service, fam)
    row = await BookQuery(dbsession).get(book.id)
    assert row is not None
    page = await make_page(dbsession, book.id, image_key="pages/1.png")
    candidate = await make_exercise(dbsession, fam.family.id, book_id=book.id)
    approved = await make_exercise(
        dbsession, fam.family.id, book_id=book.id, status=ExerciseStatus.APPROVED
    )
    exercises = ExerciseQuery(dbsession)
    await exercises.media.create(
        exercise_id=candidate.id, storage_key="figures/c.png", mime="image/png"
    )
    await exercises.media.create(
        exercise_id=approved.id, storage_key="figures/a.png", mime="image/png"
    )
    for key in ("pages/1.png", "figures/c.png", "figures/a.png"):
        await storage.put(key, b"x", "image/png")

    with pytest.raises(NotFoundError):
        await service.delete(actor_for(other.parent), book.id)
    await service.delete(actor_for(fam.parent), book.id)

    assert await BookQuery(dbsession).get(book.id) is None
    assert await exercises.get(candidate.id) is None
    assert await storage.exists(row.file_key)
    await run_after_commit(dbsession)
    assert not await storage.exists(row.file_key)
    assert not await storage.exists(page.image_key)
    assert not await storage.exists("figures/c.png")
    assert await storage.exists("figures/a.png")
    await dbsession.refresh(approved)
    assert approved.book_id is None


async def test_get_page_returns_text_and_visible_exercises(
    dbsession: AsyncSession,
) -> None:
    """A page lists its exercises; other families only see approved ones."""
    service, _, _ = _service(dbsession)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    book: Book = await make_book(
        dbsession, mine.family.id, visibility=BookVisibility.PUBLIC
    )
    page = await make_page(dbsession, book.id, kind=PageKind.EXERCISES, text="# Page")
    await make_exercise(
        dbsession,
        mine.family.id,
        book_id=book.id,
        book_page_id=page.id,
        number_in_book="1",
        status=ExerciseStatus.APPROVED,
    )
    await make_exercise(
        dbsession,
        mine.family.id,
        book_id=book.id,
        book_page_id=page.id,
        number_in_book="2",
    )

    own = await service.get_page(actor_for(mine.parent), book.id, 1)
    foreign = await service.get_page(actor_for(other.parent), book.id, 1)

    assert (own.kind, own.text, own.image_key) == (
        PageKind.EXERCISES,
        "# Page",
        page.image_key,
    )
    assert [e.number_in_book for e in own.exercises] == ["1", "2"]
    assert [e.number_in_book for e in foreign.exercises] == ["1"]
    with pytest.raises(NotFoundError):
        await service.get_page(actor_for(mine.parent), book.id, 2)
    with pytest.raises(NotFoundError):
        await service.get_page(actor_for(mine.parent), uuid.uuid4(), 1)

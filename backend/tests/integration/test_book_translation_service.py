import pytest
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.dal.book_query import BookQuery
from app.db.sql.models.book import Book
from app.db.sql.models.exercise import Exercise
from app.db.sql.models.enums import (
    BookStatus,
    BookVisibility,
    ExerciseOrigin,
    ExerciseStatus,
    Language,
    PageKind,
)
from app.services.actor import Actor
from app.services.content.book_translation_service import BookTranslationService
from app.services.content.translation_service import TranslationService
from app.services.errors import NotFoundError, PermissionDenied, ValidationError
from app.services.subjects.registry import SubjectDeps, build_default_registry
from tests.fakes import FakeLLM, FakeStorage, FakeTranslator
from tests.integration.content_factories import (
    make_book,
    make_exercise,
    make_page,
    subject_id_of,
    task_type_id_of,
)
from tests.integration.family_factories import actor_for, make_family


def _service(session: AsyncSession) -> tuple[BookTranslationService, FakeStorage]:
    storage = FakeStorage()
    registry = build_default_registry(SubjectDeps(llm=FakeLLM()))
    translation = TranslationService(session, FakeTranslator(), storage, registry, settings)
    return BookTranslationService(session, translation, storage), storage


async def _book(session: AsyncSession, storage: FakeStorage, family_id, **fields):  # noqa: ANN001, ANN003, ANN202
    fields.setdefault("status", BookStatus.READY)
    book = await make_book(session, family_id, pages_count=2, **fields)
    await storage.put(book.file_key, b"PDF", "application/pdf")
    first = await make_page(session, book.id, 1, text="Страница один", kind=PageKind.EXERCISES)
    second = await make_page(session, book.id, 2, text="   ", kind=PageKind.ANSWERS)
    for page in (first, second):
        await storage.put(page.image_key, b"PNG", "image/png")
    translatable = await make_exercise(
        session,
        family_id,
        book_id=book.id,
        book_page_id=first.id,
        number_in_book="7",
        status=ExerciseStatus.APPROVED,
        body={"question": "Сколько будет 2 + 3?"},
    )
    fixed = await make_exercise(
        session,
        family_id,
        book_id=book.id,
        book_page_id=first.id,
        number_in_book="8",
        status=ExerciseStatus.APPROVED,
        subject_id=await subject_id_of(session, "spelling"),
        task_type_id=await task_type_id_of(session, "anagram"),
        body={"letters": "тоск"},
        answer={"words": ["кост"]},
    )
    return book, first, second, translatable, fixed


async def test_translate_book_copies_pages_and_translatable_tasks(
    dbsession: AsyncSession,
) -> None:
    """The new book has translated pages and candidate tasks tied to it."""
    fam = await make_family(dbsession)
    service, storage = _service(dbsession)
    book, first, second, translatable, fixed = await _book(
        dbsession, storage, fam.family.id
    )
    dto = await service.translate_book(actor_for(fam.parent), book.id, "sl")
    created = await dbsession.get(Book, dto.id)
    assert created is not None
    assert created.translation_of_id == book.id
    assert created.language == Language.SL
    assert created.title == f"{book.title} [sl]"
    assert created.family_id == fam.family.id
    assert created.visibility == BookVisibility.FAMILY
    assert created.status == BookStatus.IMPORTING
    assert created.file_key != book.file_key
    assert await storage.get(created.file_key) == b"PDF"

    pages = await BookQuery(dbsession).pages.list_by_book(created.id)
    assert [(page.page_no, page.kind) for page in pages] == [
        (1, first.kind),
        (2, second.kind),
    ]
    assert pages[0].text == "[sl]СТРАНИЦА ОДИН"
    assert pages[1].text == "   "
    assert all(page.image_key not in {first.image_key, second.image_key} for page in pages)
    assert await storage.get(pages[0].image_key) == b"PNG"

    rows = (
        await dbsession.exec(select(Exercise).where(Exercise.book_id == created.id))
    ).all()
    assert len(rows) == 1
    row = rows[0]
    assert row.translation_of_id == translatable.id
    assert row.language == Language.SL
    assert row.origin == ExerciseOrigin.TRANSLATED
    assert row.status == ExerciseStatus.CANDIDATE
    assert row.book_page_id == pages[0].id
    assert row.number_in_book == "7"
    assert fixed.id not in {item.translation_of_id for item in rows}


async def test_translating_again_returns_the_existing_book(
    dbsession: AsyncSession,
) -> None:
    """A book is translated into a language once per family."""
    fam = await make_family(dbsession)
    service, storage = _service(dbsession)
    book, *_ = await _book(dbsession, storage, fam.family.id)
    first = await service.translate_book(actor_for(fam.parent), book.id, "sl")
    again = await service.translate_book(actor_for(fam.owner), book.id, "sl")
    assert again.id == first.id
    count = (
        await dbsession.exec(select(Book).where(Book.translation_of_id == book.id))
    ).all()
    assert len(count) == 1


async def test_a_public_book_is_translated_for_the_requesting_family(
    dbsession: AsyncSession,
) -> None:
    """Another family may translate a public book; the copy is theirs only."""
    owner = await make_family(dbsession)
    other = await make_family(dbsession)
    service, storage = _service(dbsession)
    book, *_ = await _book(
        dbsession, storage, owner.family.id, visibility=BookVisibility.PUBLIC
    )
    dto = await service.translate_book(actor_for(other.parent), book.id, "sl")
    assert dto.family_id == other.family.id
    assert dto.visibility == BookVisibility.FAMILY


async def test_translate_book_rules(dbsession: AsyncSession) -> None:
    """Language, visibility and role checks."""
    fam = await make_family(dbsession)
    other = await make_family(dbsession)
    service, storage = _service(dbsession)
    book, *_ = await _book(dbsession, storage, fam.family.id)
    with pytest.raises(ValidationError, match="already"):
        await service.translate_book(actor_for(fam.parent), book.id, "ru")
    with pytest.raises(ValidationError, match="not supported"):
        await service.translate_book(actor_for(fam.parent), book.id, "xx")
    with pytest.raises(PermissionDenied):
        await service.translate_book(actor_for(fam.child), book.id, "sl")
    with pytest.raises(NotFoundError):
        await service.translate_book(actor_for(other.parent), book.id, "sl")
    with pytest.raises(NotFoundError):
        await service.translate_book(Actor.system(), book.id, "sl")
    dto = await service.translate_book(
        Actor.system(), book.id, "sl", family_id=fam.family.id
    )
    assert dto.uploaded_by is None


async def test_only_ready_books_and_original_tasks_are_translated(
    dbsession: AsyncSession,
) -> None:
    """A book still importing is refused; rejected and translated tasks are skipped."""
    fam = await make_family(dbsession)
    service, storage = _service(dbsession)
    busy, *_ = await _book(dbsession, storage, fam.family.id, status=BookStatus.IMPORTING)
    with pytest.raises(ValidationError, match="ready"):
        await service.translate_book(actor_for(fam.parent), busy.id, "sl")
    book, first, _, translatable, _ = await _book(dbsession, storage, fam.family.id)
    await make_exercise(
        dbsession,
        fam.family.id,
        book_id=book.id,
        book_page_id=first.id,
        status=ExerciseStatus.REJECTED,
        body={"question": "Отклонённая задача 1 + 1?"},
    )
    await make_exercise(
        dbsession,
        fam.family.id,
        book_id=book.id,
        book_page_id=first.id,
        status=ExerciseStatus.APPROVED,
        origin=ExerciseOrigin.TRANSLATED,
        translation_of_id=translatable.id,
        language=Language.SL,
        body={"question": "Prevod 2 + 3?"},
    )
    dto = await service.translate_book(actor_for(fam.parent), book.id, "sl")
    rows = (
        await dbsession.exec(select(Exercise).where(Exercise.book_id == dto.id))
    ).all()
    assert [row.translation_of_id for row in rows] == [translatable.id]


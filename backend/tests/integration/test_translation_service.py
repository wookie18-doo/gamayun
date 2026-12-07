# ruff: noqa: RUF001
import uuid
from typing import Any

import pytest
from sqlalchemy import func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.dal.exercise_query import ExerciseQuery
from app.db.sql.models.book import Book
from app.db.sql.models.enums import (
    BookVisibility,
    ExerciseOrigin,
    ExerciseStatus,
    Grade,
    Language,
)
from app.db.sql.models.exercise import Exercise
from app.libs.translation.errors import TranslationError
from app.services.actor import Actor
from app.services.content.translation_service import TranslationService
from app.services.errors import (
    NotFoundError,
    PermissionDenied,
    ServiceUnavailableError,
    ValidationError,
)
from app.services.subjects.registry import SubjectDeps, build_default_registry
from tests.fakes import FakeLLM, FakeStorage, FakeTranslator
from tests.integration.content_factories import (
    make_book,
    make_exercise,
    subject_id_of,
    task_type_id_of,
)
from tests.integration.family_factories import actor_for, make_family


def _service(
    session: AsyncSession, translator: FakeTranslator | None = None
) -> tuple[TranslationService, FakeTranslator, FakeStorage]:
    translator = translator or FakeTranslator()
    storage = FakeStorage()
    registry = build_default_registry(SubjectDeps(llm=FakeLLM()))
    service = TranslationService(session, translator, storage, registry, settings)
    return service, translator, storage


async def _count_translations(session: AsyncSession, source_id: uuid.UUID) -> int:
    result = await session.exec(
        select(func.count())
        .select_from(Exercise)
        .where(col(Exercise.translation_of_id) == source_id)
    )
    return result.one()


async def test_formulas_stay_untouched_and_all_fields_are_translated(
    dbsession: AsyncSession,
) -> None:
    """Numbers and formulas are tagged; question, solution, hints translate."""
    service, translator, _ = _service(dbsession)
    fam = await make_family(dbsession)
    source = await make_exercise(
        dbsession,
        fam.family.id,
        body={"question": "Сколько будет 3/4 + 1/2 кг?"},
        answer={"value": "5/4"},
        solution="Считаем 3/4 + 1/2 = 5/4",
        hints=["Подсказка 12", "  "],
    )

    dto = await service.translate_exercise(actor_for(fam.parent), source.id, "sl")

    assert dto.body == {"question": "[sl]СКОЛЬКО БУДЕТ 3/4 + 1/2 КГ?"}
    assert dto.answer == {"value": "5/4"}
    assert dto.solution == "[sl]СЧИТАЕМ 3/4 + 1/2 = 5/4"
    assert dto.hints == ["[sl]ПОДСКАЗКА 12", "  "]
    [call] = translator.calls
    assert call["texts"] == [
        "Сколько будет <x>3/4 + 1/2</x> кг?",
        "Считаем <x>3/4 + 1/2 = 5/4</x>",
        "Подсказка <x>12</x>",
    ]
    assert (call["source_lang"], call["target_lang"]) == ("ru", "sl")
    assert call["ignore_tags"] == ["x"]


async def test_glossary_from_settings_is_passed(
    dbsession: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The glossary configured for the language pair goes to the translator."""
    monkeypatch.setattr(settings, "deepl_glossary_ids", {"ru-sl": "g1"})
    service, translator, _ = _service(dbsession)
    fam = await make_family(dbsession)
    source = await make_exercise(dbsession, fam.family.id)

    await service.translate_exercise(actor_for(fam.parent), source.id, "sl")

    assert translator.calls[0]["glossary_id"] == "g1"


async def test_translation_is_a_new_candidate_with_the_same_classification(
    dbsession: AsyncSession,
) -> None:
    """The copy is a candidate of the requesting family linked to its source."""
    service, _, _ = _service(dbsession)
    fam = await make_family(dbsession)
    book = await make_book(dbsession, fam.family.id)
    source = await make_exercise(
        dbsession,
        fam.family.id,
        book_id=book.id,
        status=ExerciseStatus.APPROVED,
        grade=Grade.G3,
        level=4,
        number_in_book="7",
    )

    dto = await service.translate_exercise(actor_for(fam.parent), source.id, "sl")

    assert dto.id != source.id
    assert dto.status == ExerciseStatus.CANDIDATE
    assert dto.origin == ExerciseOrigin.TRANSLATED
    assert dto.translation_of_id == source.id
    assert dto.language == Language.SL
    assert dto.family_id == fam.family.id
    assert (dto.book_id, dto.grade, dto.level) == (book.id, Grade.G3, 4)
    assert (dto.subject_code, dto.task_type_code) == ("math", "numeric")
    assert source.status == ExerciseStatus.APPROVED
    assert source.language == Language.RU


async def test_existing_translation_is_returned(dbsession: AsyncSession) -> None:
    """A second request returns the same exercise without translating again."""
    service, translator, _ = _service(dbsession)
    fam = await make_family(dbsession)
    source = await make_exercise(dbsession, fam.family.id)
    actor = actor_for(fam.parent)

    first = await service.translate_exercise(actor, source.id, "sl")
    second = await service.translate_exercise(actor_for(fam.owner), source.id, "sl")

    assert second.id == first.id
    assert len(translator.calls) == 1
    assert await _count_translations(dbsession, source.id) == 1
    assert [t.id for t in await service.list_translations(actor, source.id)] == [
        first.id
    ]


async def test_non_translatable_task_type_is_refused(
    dbsession: AsyncSession,
) -> None:
    """Task types flagged not translatable cannot be translated."""
    service, translator, _ = _service(dbsession)
    fam = await make_family(dbsession)
    source = await make_exercise(
        dbsession,
        fam.family.id,
        subject_id=await subject_id_of(dbsession, "spelling"),
        task_type_id=await task_type_id_of(dbsession, "missing_letter"),
        body={"word": "к_т"},
    )

    with pytest.raises(ValidationError):
        await service.translate_exercise(actor_for(fam.parent), source.id, "sl")
    assert translator.calls == []
    assert await _count_translations(dbsession, source.id) == 0


async def test_language_must_be_supported_and_different(
    dbsession: AsyncSession,
) -> None:
    """Unsupported, unknown and source languages are refused."""
    service, translator, _ = _service(dbsession)
    fam = await make_family(dbsession)
    source = await make_exercise(dbsession, fam.family.id)
    actor = actor_for(fam.parent)

    for language in ("en", "de", "ru", ""):
        with pytest.raises(ValidationError):
            await service.translate_exercise(actor, source.id, language)
    assert translator.calls == []


async def test_media_is_copied_to_new_keys(dbsession: AsyncSession) -> None:
    """Pictures are copied, so deleting one exercise keeps the other's files."""
    service, _, storage = _service(dbsession)
    fam = await make_family(dbsession)
    source = await make_exercise(dbsession, fam.family.id)
    await storage.put("src/fig.png", b"png", "image/png")
    await ExerciseQuery(dbsession).media.create(
        exercise_id=source.id, position=0, storage_key="src/fig.png", mime="image/png"
    )

    dto = await service.translate_exercise(actor_for(fam.parent), source.id, "sl")

    [key] = dto.media
    assert key != "src/fig.png"
    assert key.endswith(".png")
    assert storage.objects[key] == b"png"
    assert storage.content_types[key] == "image/png"
    assert storage.objects["src/fig.png"] == b"png"
    rows = await ExerciseQuery(dbsession).media.list_by_exercises([source.id])
    assert [row.storage_key for row in rows] == ["src/fig.png"]


async def test_foreign_or_unknown_exercise_is_not_found(
    dbsession: AsyncSession,
) -> None:
    """Another family's private exercise does not exist for the actor."""
    service, translator, _ = _service(dbsession)
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    foreign = await make_exercise(dbsession, other.family.id)

    for exercise_id in (foreign.id, uuid.uuid4()):
        with pytest.raises(NotFoundError):
            await service.translate_exercise(actor_for(mine.parent), exercise_id, "sl")
        with pytest.raises(NotFoundError):
            await service.list_translations(actor_for(mine.parent), exercise_id)
    assert translator.calls == []


async def test_parent_may_translate_child_may_not(dbsession: AsyncSession) -> None:
    """content:manage is required."""
    service, translator, _ = _service(dbsession)
    fam = await make_family(dbsession)
    source = await make_exercise(dbsession, fam.family.id)

    with pytest.raises(PermissionDenied):
        await service.translate_exercise(actor_for(fam.child), source.id, "sl")
    with pytest.raises(PermissionDenied):
        await service.list_translations(actor_for(fam.child), source.id)
    assert translator.calls == []

    dto = await service.translate_exercise(actor_for(fam.parent), source.id, "sl")
    assert dto.family_id == fam.family.id


async def test_system_actor_translates_for_the_given_family(
    dbsession: AsyncSession,
) -> None:
    """The planner translates a public exercise into a family's own copy."""
    service, _, _ = _service(dbsession)
    owner = await make_family(dbsession)
    target = await make_family(dbsession)
    book = await make_book(dbsession, owner.family.id, visibility=BookVisibility.PUBLIC)
    source = await make_exercise(
        dbsession,
        owner.family.id,
        book_id=book.id,
        status=ExerciseStatus.APPROVED,
    )

    dto = await service.translate_exercise(
        Actor.system(), source.id, "sl", family_id=target.family.id
    )

    assert dto.family_id == target.family.id
    assert dto.translation_of_id == source.id
    with pytest.raises(ValidationError):
        await service.translate_exercise(Actor.system(), source.id, "sl")
    with pytest.raises(NotFoundError):
        await service.translate_exercise(
            actor_for(target.parent), source.id, "sl", family_id=owner.family.id
        )


async def test_text_answers_are_translated_numeric_ones_are_not(
    dbsession: AsyncSession,
) -> None:
    """Logic answers carry text; they are translated item by item."""
    service, _, _ = _service(dbsession)
    fam = await make_family(dbsession)
    source = await make_exercise(
        dbsession,
        fam.family.id,
        task_type_id=await task_type_id_of(dbsession, "logic"),
        body={"question": "Кто лжёт?"},
        answer={"items": ["Аня", "Боб"]},
    )

    dto = await service.translate_exercise(actor_for(fam.parent), source.id, "sl")

    assert dto.body == {"question": "[sl]КТО ЛЖЁТ?"}
    assert dto.answer == {"items": ["[sl]АНЯ", "[sl]БОБ"]}


async def test_nothing_to_translate_skips_the_translator(
    dbsession: AsyncSession,
) -> None:
    """Formula-only bodies and unset answers are copied as they are."""
    service, translator, _ = _service(dbsession)
    fam = await make_family(dbsession)
    source = await make_exercise(
        dbsession,
        fam.family.id,
        task_type_id=await task_type_id_of(dbsession, "expression"),
        body={"expression": "3+4*2"},
        answer={"needs_answer": True},
    )

    dto = await service.translate_exercise(actor_for(fam.parent), source.id, "sl")

    assert translator.calls == []
    assert dto.body == {"expression": "3+4*2"}
    assert dto.answer == {"needs_answer": True}
    assert dto.language == Language.SL


async def test_translator_failure_creates_nothing(dbsession: AsyncSession) -> None:
    """A failing translator surfaces as unavailable and leaves no row."""
    service, _, _ = _service(dbsession, FakeTranslator(error=TranslationError("x")))
    fam = await make_family(dbsession)
    source = await make_exercise(dbsession, fam.family.id)

    with pytest.raises(ServiceUnavailableError):
        await service.translate_exercise(actor_for(fam.parent), source.id, "sl")
    assert await _count_translations(dbsession, source.id) == 0


async def test_unique_race_returns_the_winner(
    dbsession: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If a parallel request created the row first, that row is returned."""
    service, _, storage = _service(dbsession)
    fam = await make_family(dbsession)
    source = await make_exercise(dbsession, fam.family.id)
    winner = await make_exercise(
        dbsession,
        fam.family.id,
        language=Language.SL,
        origin=ExerciseOrigin.TRANSLATED,
        translation_of_id=source.id,
    )
    real = service.exercises.list_translations
    calls: list[Any] = []

    async def lookup(*args: Any, **kwargs: Any) -> list[Exercise]:
        calls.append(args)
        return [] if len(calls) == 1 else await real(*args, **kwargs)

    monkeypatch.setattr(service.exercises, "list_translations", lookup)

    dto = await service.translate_exercise(actor_for(fam.parent), source.id, "sl")

    assert dto.id == winner.id
    assert await _count_translations(dbsession, source.id) == 1
    assert storage.objects == {}


async def test_each_family_gets_its_own_translation(
    dbsession: AsyncSession,
) -> None:
    """Uniqueness is per owner: a second family gets its own copy."""
    service, translator, _ = _service(dbsession)
    owner = await make_family(dbsession)
    other = await make_family(dbsession)
    book: Book = await make_book(
        dbsession, owner.family.id, visibility=BookVisibility.PUBLIC
    )
    source = await make_exercise(
        dbsession,
        owner.family.id,
        book_id=book.id,
        status=ExerciseStatus.APPROVED,
    )

    mine = await service.translate_exercise(actor_for(owner.parent), source.id, "sl")
    theirs = await service.translate_exercise(actor_for(other.parent), source.id, "sl")
    again = await service.translate_exercise(actor_for(other.parent), source.id, "sl")

    assert theirs.id != mine.id
    assert theirs.family_id == other.family.id
    assert again.id == theirs.id
    assert len(translator.calls) == 2
    assert await _count_translations(dbsession, source.id) == 2

import importlib.util
import uuid
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import delete, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.sql.models import enums
from app.db.sql.models.book import Book, BookPage
from app.db.sql.models.catalog import Subject, TaskType, Topic
from app.db.sql.models.enums import (
    BookVisibility,
    CheckMode,
    EmbeddingPurpose,
    ExerciseOrigin,
    Grade,
    Language,
    SubmissionKind,
)
from app.db.sql.models.exercise import Exercise, ExerciseEmbedding, ExerciseMedia
from app.db.sql.models.family import Family
from app.db.sql.models.role_based import Role
from app.db.sql.models.users import User
from app.db.sql.seed import SUBJECTS, TASK_TYPES, TOPICS

_AUTO = ("auto", "photo")
_PARENT = ("parent_only", "photo")
# subject -> code -> (check_mode, submission_kind, translatable), per spec 6
_SPEC_TASK_TYPES: dict[str, dict[str, tuple[str, str, bool]]] = {
    "math": dict.fromkeys(
        ("numeric", "expression", "combinatorics", "logic", "partition", "geometry"),
        (*_AUTO, True),
    ),
    "spelling": dict.fromkeys(
        ("missing_letter", "missing_word", "anagram", "words_from_word"),
        (*_AUTO, False),
    ),
    "copybook": dict.fromkeys(("letter", "joining", "word"), (*_PARENT, False)),
    "drawing": {"copy_picture": (*_PARENT, True)},
    "retelling": {"retell": ("assisted", "voice", True)},
}
_VECTOR_DIM = 1536


async def _subject_id(session: AsyncSession, code: str) -> int:
    result = await session.exec(select(Subject.id).where(Subject.code == code))
    value = result.one()
    assert value is not None
    return value


async def _task_type_id(session: AsyncSession, subject: str, code: str) -> int:
    result = await session.exec(
        select(TaskType.id)
        .join(Subject, Subject.id == TaskType.subject_id)  # type: ignore[arg-type]
        .where(Subject.code == subject, TaskType.code == code)
    )
    value = result.one()
    assert value is not None
    return value


async def _make_family(session: AsyncSession) -> Family:
    family = Family(name="Test", timezone="UTC")
    session.add(family)
    await session.flush()
    return family


async def _make_user(session: AsyncSession, family: Family) -> User:
    role_id = (await session.exec(select(Role.id).where(Role.name == "owner"))).one()
    suffix = uuid.uuid4().hex
    user = User(
        email=f"{suffix}@example.com",
        hashed_password="x",
        username=suffix,
        first_name="A",
        last_name="B",
        family_id=family.id,
        role_id=role_id,
    )
    session.add(user)
    await session.flush()
    return user


async def _make_book(
    session: AsyncSession, family: Family, user: User, **overrides: Any
) -> Book:
    values: dict[str, Any] = {
        "family_id": family.id,
        "uploaded_by": user.id,
        "title": "Workbook",
        "subject_id": await _subject_id(session, "math"),
        "grade": Grade.G2,
        "language": Language.RU,
        "file_key": "books/a.pdf",
    }
    values.update(overrides)
    book = Book(**values)
    session.add(book)
    await session.flush()
    return book


async def _make_exercise(session: AsyncSession, **overrides: Any) -> Exercise:
    values: dict[str, Any] = {
        "subject_id": await _subject_id(session, "math"),
        "task_type_id": await _task_type_id(session, "math", "numeric"),
        "grade": Grade.G2,
        "language": Language.RU,
        "origin": ExerciseOrigin.BOOK,
        "body": {"text": "2 + 2 = ?"},
    }
    values.update(overrides)
    exercise = Exercise(**values)
    session.add(exercise)
    await session.flush()
    return exercise


async def _count(session: AsyncSession, model: Any, column: Any, value: Any) -> int:
    result = await session.exec(
        select(func.count()).select_from(model).where(column == value)
    )
    return result.one()


async def test_seeded_subjects(dbsession: AsyncSession) -> None:
    """The five spec subjects are seeded and enabled."""
    result = await dbsession.exec(select(Subject.code, Subject.is_enabled))
    rows = dict(result.all())
    assert rows == dict.fromkeys(_SPEC_TASK_TYPES, True)


async def test_seeded_task_types_match_spec_table(dbsession: AsyncSession) -> None:
    """Task types match spec section 6: codes, check mode, kind, translatable."""
    result = await dbsession.exec(
        select(
            Subject.code,
            TaskType.code,
            TaskType.check_mode,
            TaskType.submission_kind,
            TaskType.translatable,
            TaskType.is_enabled,
        ).join(Subject, Subject.id == TaskType.subject_id)  # type: ignore[arg-type]
    )
    actual: dict[str, dict[str, tuple[str, str, bool]]] = {}
    for subject, code, check_mode, kind, translatable, enabled in result.all():
        assert enabled is True
        actual.setdefault(subject, {})[code] = (
            check_mode.value,
            kind.value,
            translatable,
        )
    assert actual == _SPEC_TASK_TYPES


async def test_seeded_topics_have_math_tree(dbsession: AsyncSession) -> None:
    """Math has a topic tree whose children point at existing parents."""
    math_id = await _subject_id(dbsession, "math")
    result = await dbsession.exec(
        select(Topic.id, Topic.code, Topic.parent_id).where(Topic.subject_id == math_id)
    )
    rows = result.all()
    by_id = {row[0]: row[1] for row in rows}
    parents = {row[1]: by_id.get(row[2]) for row in rows}
    assert parents["arithmetic"] is None
    assert parents["addition_subtraction"] == "arithmetic"
    assert {"combinatorics", "logic", "geometry", "word_problems"} <= set(parents)


async def test_task_type_code_unique_within_subject(dbsession: AsyncSession) -> None:
    """A subject cannot have two task types with the same code."""
    dbsession.add(
        TaskType(
            subject_id=await _subject_id(dbsession, "math"),
            code="numeric",
            name="Dup",
            check_mode=CheckMode.AUTO,
            submission_kind=SubmissionKind.PHOTO,
        )
    )
    with pytest.raises(IntegrityError):
        await dbsession.flush()


async def test_book_defaults(dbsession: AsyncSession) -> None:
    """A new book is family-visible, regular track, uploaded, zero pages."""
    family = await _make_family(dbsession)
    user = await _make_user(dbsession, family)
    book = await _make_book(dbsession, family, user)
    await dbsession.refresh(book)
    assert book.visibility == BookVisibility.FAMILY
    assert book.track == enums.Track.REGULAR
    assert book.status == enums.BookStatus.UPLOADED
    assert book.pages_count == 0


async def test_book_page_unique_per_book(dbsession: AsyncSession) -> None:
    """The same page number cannot repeat within one book."""
    family = await _make_family(dbsession)
    user = await _make_user(dbsession, family)
    book = await _make_book(dbsession, family, user)
    dbsession.add(BookPage(book_id=book.id, page_no=1, image_key="p1.png"))
    await dbsession.flush()
    dbsession.add(BookPage(book_id=book.id, page_no=1, image_key="p1b.png"))
    with pytest.raises(IntegrityError):
        await dbsession.flush()


async def test_book_page_number_may_repeat_across_books(
    dbsession: AsyncSession,
) -> None:
    """Different books may both have a page 1."""
    family = await _make_family(dbsession)
    user = await _make_user(dbsession, family)
    first = await _make_book(dbsession, family, user)
    second = await _make_book(dbsession, family, user, title="Other")
    dbsession.add(BookPage(book_id=first.id, page_no=1, image_key="a.png"))
    dbsession.add(BookPage(book_id=second.id, page_no=1, image_key="b.png"))
    await dbsession.flush()


async def test_exercise_translation_unique_per_language_and_family(
    dbsession: AsyncSession,
) -> None:
    """A family may hold one translation per language; families are separate."""
    original = await _make_exercise(dbsession)
    family = await _make_family(dbsession)
    other = await _make_family(dbsession)
    values: dict[str, Any] = {
        "translation_of_id": original.id,
        "language": Language.SL,
        "origin": ExerciseOrigin.TRANSLATED,
    }
    await _make_exercise(dbsession, family_id=family.id, **values)
    await _make_exercise(dbsession, family_id=other.id, **values)
    dbsession.add(
        Exercise(
            subject_id=original.subject_id,
            task_type_id=original.task_type_id,
            grade=Grade.G2,
            family_id=family.id,
            body={},
            **values,
        )
    )
    with pytest.raises(IntegrityError):
        await dbsession.flush()


async def test_exercise_translation_to_other_language_allowed(
    dbsession: AsyncSession,
) -> None:
    """Translations into different languages coexist."""
    original = await _make_exercise(dbsession)
    for language in (Language.SL, Language.EN):
        await _make_exercise(
            dbsession,
            translation_of_id=original.id,
            language=language,
            origin=ExerciseOrigin.TRANSLATED,
        )


async def test_exercise_without_translation_link_not_unique(
    dbsession: AsyncSession,
) -> None:
    """Exercises with no translation_of_id may share a language."""
    await _make_exercise(dbsession)
    await _make_exercise(dbsession)


async def test_exercise_body_answer_roundtrip(dbsession: AsyncSession) -> None:
    """JSONB body and answer and the hints array survive a reload."""
    body = {"text": "Сколько?", "items": [1, 2, {"x": None}], "ok": True}
    answer = {"value": 4, "alternatives": ["4", "four"]}
    exercise = await _make_exercise(
        dbsession,
        body=body,
        answer=answer,
        solution="2 + 2",
        hints=["подумай", "сложи"],
    )
    await dbsession.refresh(exercise)
    assert exercise.body == body
    assert exercise.answer == answer
    assert exercise.hints == ["подумай", "сложи"]
    assert exercise.level == 1
    assert exercise.status == enums.ExerciseStatus.CANDIDATE


async def test_exercise_answer_and_hints_defaults(dbsession: AsyncSession) -> None:
    """Answer is optional and hints default to an empty list."""
    exercise = await _make_exercise(dbsession)
    await dbsession.refresh(exercise)
    assert exercise.answer is None
    assert exercise.hints == []


async def test_embedding_accepts_full_dimension_vector(
    dbsession: AsyncSession,
) -> None:
    """A 1536-float vector is stored and has the expected dimension."""
    exercise = await _make_exercise(dbsession)
    embedding = ExerciseEmbedding(
        exercise_id=exercise.id,
        purpose=EmbeddingPurpose.FULL,
        text="story",
        model="test-model",
        vector=[0.5] * _VECTOR_DIM,
    )
    dbsession.add(embedding)
    await dbsession.flush()
    result = await dbsession.exec(
        text("select vector_dims(vector) from exercise_embedding")  # type: ignore[call-overload]
    )
    assert result.scalar_one() == _VECTOR_DIM


async def test_embedding_rejects_wrong_dimension(dbsession: AsyncSession) -> None:
    """A vector with the wrong number of floats cannot be stored."""
    exercise = await _make_exercise(dbsession)
    dbsession.add(
        ExerciseEmbedding(
            exercise_id=exercise.id,
            purpose=EmbeddingPurpose.SENTENCE,
            text="s",
            model="test-model",
            vector=[0.1, 0.2, 0.3],
        )
    )
    with pytest.raises(StatementError):
        await dbsession.flush()


async def test_deleting_family_cascades_to_books_and_exercises(
    dbsession: AsyncSession,
) -> None:
    """Hard-deleting a family removes its books, pages, exercises and media."""
    family = await _make_family(dbsession)
    user = await _make_user(dbsession, family)
    book = await _make_book(dbsession, family, user)
    page = BookPage(book_id=book.id, page_no=1, image_key="p.png")
    dbsession.add(page)
    await dbsession.flush()
    exercise = await _make_exercise(
        dbsession, family_id=family.id, book_id=book.id, book_page_id=page.id
    )
    dbsession.add(
        ExerciseMedia(exercise_id=exercise.id, storage_key="m.png", mime="image/png")
    )
    dbsession.add(
        ExerciseEmbedding(
            exercise_id=exercise.id,
            purpose=EmbeddingPurpose.FULL,
            text="t",
            model="m",
            vector=[0.0] * _VECTOR_DIM,
        )
    )
    await dbsession.flush()
    book_id, exercise_id = book.id, exercise.id

    # FamilyService.delete removes users first; user.family_id is not cascading
    await dbsession.exec(delete(User).where(User.id == user.id))  # type: ignore[call-overload]
    await dbsession.exec(delete(Family).where(Family.id == family.id))  # type: ignore[call-overload]

    assert await _count(dbsession, Book, Book.id, book_id) == 0
    assert await _count(dbsession, BookPage, BookPage.book_id, book_id) == 0
    assert await _count(dbsession, Exercise, Exercise.id, exercise_id) == 0
    assert (
        await _count(dbsession, ExerciseMedia, ExerciseMedia.exercise_id, exercise_id)
        == 0
    )
    assert (
        await _count(
            dbsession, ExerciseEmbedding, ExerciseEmbedding.exercise_id, exercise_id
        )
        == 0
    )


async def test_deleting_family_keeps_other_family_exercise_of_public_book(
    dbsession: AsyncSession,
) -> None:
    """An exercise of another family survives deletion of a public book owner."""
    owner_family = await _make_family(dbsession)
    owner = await _make_user(dbsession, owner_family)
    book = await _make_book(
        dbsession, owner_family, owner, visibility=BookVisibility.PUBLIC
    )
    other_family = await _make_family(dbsession)
    exercise = await _make_exercise(
        dbsession, family_id=other_family.id, book_id=book.id
    )
    exercise_id = exercise.id

    await dbsession.exec(delete(User).where(User.id == owner.id))  # type: ignore[call-overload]
    await dbsession.exec(delete(Family).where(Family.id == owner_family.id))  # type: ignore[call-overload]
    await dbsession.refresh(exercise)

    assert await _count(dbsession, Exercise, Exercise.id, exercise_id) == 1
    assert exercise.book_id is None


async def test_removing_user_keeps_family_book(dbsession: AsyncSession) -> None:
    """Deleting the uploader leaves the family's book with uploaded_by NULL."""
    family = await _make_family(dbsession)
    user = await _make_user(dbsession, family)
    book = await _make_book(dbsession, family, user)
    await dbsession.exec(delete(User).where(User.id == user.id))  # type: ignore[call-overload]
    await dbsession.refresh(book)
    assert book.uploaded_by is None
    assert book.family_id == family.id


@pytest.mark.parametrize("level", [0, 11])
async def test_exercise_level_out_of_range_rejected(
    dbsession: AsyncSession, level: int
) -> None:
    """Exercise level must be between 1 and 10."""
    with pytest.raises(IntegrityError):
        async with dbsession.begin_nested():
            await _make_exercise(dbsession, level=level)


async def test_exercise_level_bounds_accepted(dbsession: AsyncSession) -> None:
    """Levels 1 and 10 are valid."""
    await _make_exercise(dbsession, level=1)
    await _make_exercise(dbsession, level=10)


def test_migration_seed_matches_seed_module() -> None:
    """The frozen migration literals equal seed.py and the Python enums."""
    path = (
        Path(__file__).resolve().parents[2]
        / "app/db/sql/migrations/versions"
        / "2026-11-23-14-00_c9e3a7b5d128_catalog.py"
    )
    spec = importlib.util.spec_from_file_location("catalog_migration", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert tuple(module._SUBJECTS) == SUBJECTS
    assert tuple(module._TASK_TYPES) == TASK_TYPES
    assert tuple(module._TOPICS) == TOPICS
    python_enums = {
        "track": enums.Track,
        "check_mode": enums.CheckMode,
        "submission_kind": enums.SubmissionKind,
        "book_visibility": enums.BookVisibility,
        "book_status": enums.BookStatus,
        "page_kind": enums.PageKind,
        "exercise_status": enums.ExerciseStatus,
        "exercise_origin": enums.ExerciseOrigin,
        "embedding_purpose": enums.EmbeddingPurpose,
    }
    assert set(module._NEW_ENUMS) == set(python_enums)
    for name, enum_cls in python_enums.items():
        assert module._NEW_ENUMS[name] == tuple(member.value for member in enum_cls)
    assert tuple(member.value for member in enums.Grade) == module._GRADES
    assert tuple(member.value for member in enums.Language) == module._LANGUAGES

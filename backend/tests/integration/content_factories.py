import io
import uuid
from typing import Any

from PIL import Image
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.book_query import BookQuery
from app.dal.exercise_query import ExerciseQuery
from app.dal.subject_query import SubjectQuery
from app.db.sql.models.book import Book, BookPage
from app.db.sql.models.enums import (
    ExerciseOrigin,
    ExerciseStatus,
    Grade,
    Language,
)
from app.db.sql.models.exercise import Exercise

PDF_BYTES = b"%PDF-1.4\n%test"


def make_png(width: int = 100, height: int = 100) -> bytes:
    """
    Build a small valid PNG.

    :param width: image width.
    :param height: image height.
    :return: PNG file content.
    """
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="PNG")
    return buffer.getvalue()


async def subject_id_of(session: AsyncSession, code: str = "math") -> int:
    """
    Look up a seeded subject.

    :param session: session to read with.
    :param code: subject code.
    :return: subject id.
    """
    subject = await SubjectQuery(session).get_subject_by_code(code)
    assert subject is not None
    assert subject.id is not None
    return subject.id


async def task_type_id_of(session: AsyncSession, code: str = "numeric") -> int:
    """
    Look up a seeded task type by code.

    :param session: session to read with.
    :param code: task type code.
    :return: task type id.
    """
    codes = await SubjectQuery(session).task_type_codes()
    return next(pk for pk, value in codes.items() if value == code)


async def make_book(
    session: AsyncSession,
    family_id: uuid.UUID,
    uploaded_by: uuid.UUID | None = None,
    **overrides: Any,
) -> Book:
    """
    Insert a math book of grade 1 in Russian.

    :param session: session to write with.
    :param family_id: owner family.
    :param uploaded_by: uploader user id.
    :param overrides: extra book fields.
    :return: the flushed book.
    """
    values: dict[str, Any] = {
        "family_id": family_id,
        "uploaded_by": uploaded_by,
        "title": "Book",
        "subject_id": await subject_id_of(session),
        "grade": Grade.G1,
        "language": Language.RU,
        "file_key": f"books/{family_id}/{uuid.uuid4()}/source.pdf",
    }
    values.update(overrides)
    return await BookQuery(session).create(**values)


async def make_page(
    session: AsyncSession, book_id: uuid.UUID, page_no: int = 1, **overrides: Any
) -> BookPage:
    """
    Insert a book page.

    :param session: session to write with.
    :param book_id: book of the page.
    :param page_no: page number.
    :param overrides: extra page fields.
    :return: the flushed page.
    """
    values: dict[str, Any] = {
        "book_id": book_id,
        "page_no": page_no,
        "image_key": f"pages/{book_id}/{page_no}.png",
    }
    values.update(overrides)
    return await BookQuery(session).pages.create(**values)


async def make_exercise(
    session: AsyncSession, family_id: uuid.UUID | None, **overrides: Any
) -> Exercise:
    """
    Insert a numeric math exercise, a candidate from a book by default.

    :param session: session to write with.
    :param family_id: owner family.
    :param overrides: extra exercise fields.
    :return: the flushed exercise.
    """
    values: dict[str, Any] = {
        "family_id": family_id,
        "subject_id": await subject_id_of(session),
        "task_type_id": await task_type_id_of(session),
        "grade": Grade.G1,
        "language": Language.RU,
        "status": ExerciseStatus.CANDIDATE,
        "origin": ExerciseOrigin.BOOK,
        "body": {"question": "Q"},
        "answer": {"value": "4"},
        "hints": [],
    }
    values.update(overrides)
    return await ExerciseQuery(session).create(**values)

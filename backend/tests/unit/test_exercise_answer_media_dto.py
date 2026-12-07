import uuid
from collections.abc import Sequence

import pytest

from app.api.v1.exercises.schema import to_exercise_read
from app.db.sql.models.enums import (
    ExerciseOrigin,
    ExerciseStatus,
    Grade,
    Language,
    Track,
)
from app.services.dto.exercise import ExerciseDTO, answer_needs_input


class _Links:
    async def urls_for(self, keys: Sequence[str]) -> list[str]:
        return [f"link://{key}" for key in keys]


def _dto(**extra: object) -> ExerciseDTO:
    values: dict[str, object] = {
        "id": uuid.uuid4(),
        "family_id": None,
        "book_id": None,
        "book_page_id": None,
        "number_in_book": None,
        "subject_code": "math",
        "task_type_code": "geometry",
        "topic_code": None,
        "grade": Grade.G2,
        "track": Track.REGULAR,
        "level": 3,
        "language": Language.RU,
        "status": ExerciseStatus.CANDIDATE,
        "origin": ExerciseOrigin.BOOK,
        "parent_exercise_id": None,
        "body": {"question": "Нарисуй два треугольника"},
        "answer": {"needs_answer": True},
        "solution": None,
        "hints": [],
        "needs_answer": True,
        "media": ["c/0.png"],
    }
    values.update(extra)
    return ExerciseDTO(**values)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("answer", "has_picture", "expected"),
    [
        (None, False, True),
        ({"needs_answer": True}, False, True),
        ({"value": "4"}, False, False),
        (None, True, False),
        ({"needs_answer": True}, True, False),
    ],
)
def test_a_picture_answers_a_task_that_has_no_text_answer(
    answer: dict | None, has_picture: bool, expected: bool
) -> None:
    """An answer picture counts as an answer when approving."""
    assert answer_needs_input(answer, has_answer_media=has_picture) is expected


def test_the_default_keeps_the_old_meaning() -> None:
    """Callers that know nothing about pictures behave as before."""
    assert answer_needs_input(None) is True
    assert answer_needs_input({"value": "1"}) is False


async def test_the_api_exposes_answer_pictures_apart_from_the_condition() -> None:
    """Condition and answer pictures are two separate lists of links."""
    dto = _dto(answer_media=["a/0.png", "a/1.png"], needs_answer=False)

    read = await to_exercise_read(dto, _Links())  # type: ignore[arg-type]

    assert read.media_urls == ["link://c/0.png"]
    assert read.answer_media_urls == ["link://a/0.png", "link://a/1.png"]


async def test_an_exercise_without_answer_pictures_has_an_empty_list() -> None:
    """The new list is always present."""
    read = await to_exercise_read(_dto(), _Links())  # type: ignore[arg-type]

    assert read.answer_media_urls == []

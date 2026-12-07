import uuid
from typing import Any

import pytest

from app.db.sql.models.enums import ExerciseOrigin, Grade, Language
from app.db.sql.models.exercise import Exercise
from app.services.subjects.base import ExtractedAnswer, SubmissionInput
from app.services.subjects.math import MathModule


def _exercise(body: dict[str, Any], answer: dict[str, Any] | None) -> Exercise:
    return Exercise(
        subject_id=1,
        task_type_id=1,
        grade=Grade.G3,
        language=Language.RU,
        origin=ExerciseOrigin.GENERATED,
        body=body,
        answer=answer,
    )


def _sub(answer: str | None, *, readable: bool = True, **kw: Any) -> SubmissionInput:
    return SubmissionInput(
        assignment_id=uuid.uuid4(),
        exercise_id=uuid.uuid4(),
        extracted=ExtractedAnswer(readable=readable, extracted_answer=answer, **kw),
    )


_NUMERIC = _exercise({"question": "Сколько?"}, {"value": "7/2"})
_PARTITION = _exercise(
    {
        "cells": [[1, 1, 1], [1, 1, 1]],
        "parts": 2,
        "constraints": [{"type": "equal_area"}, {"type": "connected"}],
    },
    {"assignment": [[1, 1, 1], [2, 2, 2]]},
)


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("3,5", "correct"),
        ("7/2", "correct"),
        ("3 1/2", "correct"),
        ("3,4", "incorrect"),
    ],
)
async def test_numeric_compares_normalized_numbers(answer: str, expected: str) -> None:
    """Numbers are compared by value, not by spelling."""
    result = await MathModule().check(_NUMERIC, _sub(answer))

    assert result.result == expected
    assert result.extracted_answer == answer
    assert result.details["expected"] == "7/2"


async def test_details_include_normalized_values() -> None:
    """Details show what both sides were normalized to."""
    result = await MathModule().check(_NUMERIC, _sub("1 000"))

    assert result.details == {"mode": "number", "expected": "7/2", "extracted": "1000"}


async def test_expression_and_geometry_with_units() -> None:
    """Units and trailing full stops do not matter."""
    expression = _exercise({"expression": "2+3*4"}, {"value": "14"})
    geometry = _exercise(
        {"question": "Площадь?", "figure": {"shape": "square"}},
        {"value": "12", "unit": "cm2"},
    )

    assert (await MathModule().check(expression, _sub("14."))).result == "correct"
    assert (await MathModule().check(geometry, _sub("12 см"))).result == "correct"
    assert (await MathModule().check(geometry, _sub("13 см"))).result == "incorrect"


async def test_combinatorics_integer_answer() -> None:
    """A stored integer count is compared with the extracted text."""
    exercise = _exercise({"question": "Сколько способов?"}, {"value": 24})

    assert (await MathModule().check(exercise, _sub("24"))).result == "correct"
    assert (await MathModule().check(exercise, _sub("25"))).result == "incorrect"
    assert (await MathModule().check(exercise, _sub("1 24"))).result == "needs_parent"


async def test_logic_items_in_any_order() -> None:
    """A set answer matches in any order."""
    exercise = _exercise({"question": "Кто?"}, {"items": ["Аня", "Боря"]})

    right = await MathModule().check(exercise, _sub("Боря; аня"))
    wrong = await MathModule().check(exercise, _sub("Аня"))

    assert right.result == "correct"
    assert right.details["mode"] == "set"
    assert wrong.result == "incorrect"


async def test_logic_text_and_number_answers() -> None:
    """Text answers ignore case, punctuation and ё; numbers compare by value."""
    word = _exercise({"question": "Кто?"}, {"text": "Ёж"})
    number = _exercise({"question": "Сколько?"}, {"text": "3,5"})

    assert (await MathModule().check(word, _sub("  еж. "))).result == "correct"
    assert (await MathModule().check(word, _sub("уж"))).result == "incorrect"
    assert (await MathModule().check(number, _sub("7/2"))).result == "correct"
    assert (await MathModule().check(number, _sub("3,6"))).result == "incorrect"


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("1 1 1 / 2 2 2", "correct"),
        ("1 1 2 / 1 2 2", "correct"),
        ("1 1 1 / 1 2 2", "incorrect"),
        ("кусочки", "needs_parent"),
        ("1 1 / 2 2", "needs_parent"),
    ],
)
async def test_partition_accepts_any_valid_variant(answer: str, expected: str) -> None:
    """Any valid cut is correct, not only the stored one."""
    result = await MathModule().check(_PARTITION, _sub(answer))

    assert result.result == expected


async def test_partition_with_unknown_constraint_goes_to_parent() -> None:
    """A task the validator cannot judge is left to the parent."""
    exercise = _exercise(
        {"cells": [[1, 1]], "parts": 2, "constraints": [{"type": "magic"}]},
        {"assignment": [[1, 2]]},
    )

    assert (await MathModule().check(exercise, _sub("1 2"))).result == "needs_parent"


@pytest.mark.parametrize("answer", [None, "", "   "])
async def test_missing_answer_is_unreadable(answer: str | None) -> None:
    """Nothing extracted means unreadable."""
    result = await MathModule().check(_NUMERIC, _sub(answer))

    assert result.result == "unreadable"


async def test_not_readable_is_unreadable_even_with_text() -> None:
    """The readable flag wins over any extracted text."""
    result = await MathModule().check(
        _NUMERIC,
        _sub("3,5", readable=False, confidence=0.2, work_summary="blurry"),
    )

    assert result.result == "unreadable"
    assert result.confidence == 0.2
    assert result.work_summary == "blurry"


async def test_no_extraction_at_all_is_unreadable() -> None:
    """A submission without extraction data is unreadable."""
    sub = SubmissionInput(assignment_id=uuid.uuid4(), exercise_id=uuid.uuid4())

    result = await MathModule().check(_NUMERIC, sub)

    assert result.result == "unreadable"
    assert result.confidence is None


async def test_unparsable_number_goes_to_parent() -> None:
    """Text that is not a number cannot be compared by code."""
    result = await MathModule().check(_NUMERIC, _sub("не знаю"))

    assert result.result == "needs_parent"


async def test_no_stored_answer_goes_to_parent() -> None:
    """Without a stored answer there is nothing to compare with."""
    result = await MathModule().check(_exercise({"question": "Q"}, None), _sub("1"))

    assert result.result == "needs_parent"


@pytest.mark.parametrize("confidence", [None, 0.0, 0.42, 1.0])
@pytest.mark.parametrize("answer", ["3,5", "9"])
async def test_confidence_and_extraction_fields_pass_through(
    answer: str, confidence: float | None
) -> None:
    """Confidence is never used to decide; fields are copied as they are."""
    result = await MathModule().check(
        _NUMERIC,
        _sub(
            answer,
            confidence=confidence,
            work_summary="решил делением",
            error_location="шаг 2",
        ),
    )

    assert result.confidence == confidence
    assert result.work_summary == "решил делением"
    assert result.error_location == "шаг 2"
    assert result.result == ("correct" if answer == "3,5" else "incorrect")

import uuid
from typing import Any

import pytest
from pydantic import ValidationError

from app.db.sql.models.enums import ExerciseOrigin, Grade, Language
from app.db.sql.models.exercise import Exercise
from app.services.subjects.base import ExtractedAnswer, SubmissionInput
from app.services.subjects.math import MathModule

_MULTI = ("expression", "geometry", "combinatorics")


def _schema(kind: str) -> Any:
    return MathModule.answers[kind]


@pytest.mark.parametrize(
    ("kind", "answer"),
    [
        ("expression", {"items": ["12", "7/2", "-3,5"]}),
        ("geometry", {"items": ["12", "15"], "unit": "см"}),
        ("combinatorics", {"items": [6, 12]}),
        ("expression", {"value": "4"}),
        ("geometry", {"value": "4", "unit": "см"}),
        ("combinatorics", {"value": 6}),
        ("logic", {"items": ["a", "b"]}),
        ("logic", {"text": "Vera"}),
    ],
)
def test_several_answers_and_single_answers_both_fit(
    kind: str, answer: dict[str, Any]
) -> None:
    """Old single answers stay valid; the new list form is accepted."""
    assert _schema(kind).model_validate(answer)


@pytest.mark.parametrize("kind", _MULTI)
def test_exactly_one_of_value_and_items_is_required(kind: str) -> None:
    """Giving both, or neither, is refused like for logic."""
    one = 6 if kind == "combinatorics" else "6"
    with pytest.raises(ValidationError):
        _schema(kind).model_validate({"value": one, "items": [one]})
    with pytest.raises(ValidationError):
        _schema(kind).model_validate({})
    with pytest.raises(ValidationError):
        _schema(kind).model_validate({"items": []})


@pytest.mark.parametrize(
    ("kind", "items"),
    [("geometry", ["12", "abc"]), ("geometry", ["1/0"]), ("combinatorics", [-1])],
)
def test_every_item_is_checked_like_a_single_value(
    kind: str, items: list[Any]
) -> None:
    """A bad item, such as a non-number or a zero divisor, is refused."""
    with pytest.raises(ValidationError):
        _schema(kind).model_validate({"items": items})


def test_numeric_stays_a_single_answer() -> None:
    """Only the other four types take several answers."""
    with pytest.raises(ValidationError):
        _schema("numeric").model_validate({"items": ["1", "2"]})


def _exercise(answer: dict[str, Any]) -> Exercise:
    return Exercise(
        subject_id=1,
        task_type_id=1,
        grade=Grade.G3,
        language=Language.RU,
        origin=ExerciseOrigin.GENERATED,
        body={"question": "Q"},
        answer=answer,
    )


def _sub(text: str) -> SubmissionInput:
    return SubmissionInput(
        assignment_id=uuid.uuid4(),
        exercise_id=uuid.uuid4(),
        extracted=ExtractedAnswer(readable=True, extracted_answer=text),
    )


@pytest.mark.parametrize(
    ("answer", "text", "expected"),
    [
        ({"items": ["12", "15"]}, "15; 12", "correct"),
        ({"items": ["12", "15"]}, "12", "incorrect"),
        ({"items": ["12", "15"]}, "12; 15; 18", "incorrect"),
        ({"items": ["3.5", "4"]}, "3,5; 4", "correct"),
        ({"items": ["1/2", "3/4"]}, "3/4; 1/2", "correct"),
        ({"items": ["12", "15"], "unit": "см"}, "12 см; 15 см", "correct"),
        ({"items": [6, 12]}, "12; 6", "correct"),
        ({"items": [6, 12]}, "6", "incorrect"),
        ({"items": ["12", "15"]}, "12\n15", "correct"),
        ({"items": ["12", "15"]}, "12\r\n15", "correct"),
        ({"items": [6, 12]}, "12\n6", "correct"),
    ],
)
async def test_every_listed_answer_is_required(
    answer: dict[str, Any], text: str, expected: str
) -> None:
    """The child must give all of them, in any order, and nothing extra."""
    result = await MathModule().check(_exercise(answer), _sub(text))

    assert result.result == expected


@pytest.mark.parametrize("text", ["12, 15", "12,15", "12 15", "12 и 15"])
async def test_commas_and_spaces_do_not_separate_the_answers(text: str) -> None:
    """Only semicolons and line breaks do, so these read as one item."""
    result = await MathModule().check(_exercise({"items": ["12", "15"]}), _sub(text))

    assert result.result == "incorrect"


@pytest.mark.parametrize(
    "answer",
    [
        {"value": "x+12=40; x=28"},
        {"value": "x = 28"},
        {"items": ["x+12=40", "x=28"]},
        {"value": "12"},
    ],
)
def test_an_expression_answer_may_be_plain_text(answer: dict[str, Any]) -> None:
    """Prose puzzles filed as expressions have answers that are not numbers."""
    assert _schema("expression").model_validate(answer)


@pytest.mark.parametrize("answer", [{"value": ""}, {"value": "   "}, {"items": [""]}])
def test_an_expression_answer_still_needs_some_text(answer: dict[str, Any]) -> None:
    """Blank answers are refused."""
    with pytest.raises(ValidationError):
        _schema("expression").model_validate(answer)


@pytest.mark.parametrize("kind", ["numeric", "geometry"])
def test_other_numeric_types_still_require_numbers(kind: str) -> None:
    """Only expression takes free text."""
    with pytest.raises(ValidationError):
        _schema(kind).model_validate({"value": "x=28"})


async def test_a_text_answer_to_an_expression_goes_to_the_parent() -> None:
    """The checker cannot compare it as a number, so the parent decides."""
    result = await MathModule().check(
        _exercise({"value": "x+12=40; x=28"}), _sub("x=28")
    )

    assert result.result == "needs_parent"


async def test_text_items_of_an_expression_go_to_the_parent() -> None:
    """Equations cannot be compared as text, so the parent decides."""
    exercise = _exercise({"items": ["x+12=40", "x=28"]})
    exercise.body = {"expression": "Solve and name the equation"}

    result = await MathModule().check(exercise, _sub("x = 28; x + 12 = 40"))

    assert result.result == "needs_parent"


async def test_numeric_items_of_an_expression_are_still_checked_automatically() -> None:
    """Only non-numeric answers are left to the parent."""
    exercise = _exercise({"items": ["3", "-3"]})
    exercise.body = {"expression": "x * x = 9"}

    right = await MathModule().check(exercise, _sub("3; -3"))
    wrong = await MathModule().check(exercise, _sub("3"))

    assert (right.result, wrong.result) == ("correct", "incorrect")

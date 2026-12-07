from app.db.sql.models.enums import ExerciseOrigin, Grade, Language
from app.db.sql.models.exercise import Exercise, ExerciseMedia
from app.services.subjects.math import MathModule


def _exercise(body: dict[str, object], hints: list[str] | None = None) -> Exercise:
    return Exercise(
        subject_id=1,
        task_type_id=1,
        grade=Grade.G3,
        language=Language.RU,
        origin=ExerciseOrigin.GENERATED,
        body=body,
        hints=hints or [],
    )


def test_render_question_with_media_in_position_order() -> None:
    """Render question with media in position order."""
    exercise = _exercise({"question": "How many apples?"}, hints=["count"])
    media = [
        ExerciseMedia(
            exercise_id=exercise.id, position=1, storage_key="b.png", mime="image/png"
        ),
        ExerciseMedia(
            exercise_id=exercise.id, position=0, storage_key="a.png", mime="image/png"
        ),
    ]

    card = MathModule().render(exercise, media)

    assert card.text == "How many apples?"
    assert card.images == ["a.png", "b.png"]
    assert card.hint_available is True
    assert card.kind == "math"


def test_render_expression_without_hints() -> None:
    """Render expression without hints."""
    card = MathModule().render(_exercise({"expression": "2+3"}))

    assert card.text == "2+3"
    assert card.images == []
    assert card.hint_available is False


def test_render_partition_includes_grid() -> None:
    """Render partition includes grid."""
    body = {"cells": [[1, 0], [0, 1]], "parts": 2, "constraints": [{}]}

    card = MathModule().render(_exercise(body))

    assert card.text == "1 0\n0 1"


def test_answer_pictures_are_never_rendered_for_the_child() -> None:
    """The reference drawing must not reach the card a child sees."""
    exercise = _exercise({"question": "Draw two triangles"})
    media = [
        ExerciseMedia(
            exercise_id=exercise.id, position=0, storage_key="cond.png", mime="image/png"
        ),
        ExerciseMedia(
            exercise_id=exercise.id,
            position=0,
            storage_key="answer.png",
            mime="image/png",
            is_answer=True,
        ),
    ]

    card = MathModule().render(exercise, media)

    assert card.images == ["cond.png"]


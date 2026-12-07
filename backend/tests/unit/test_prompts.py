import pytest
from jinja2 import UndefinedError

from app.services.subjects.prompts import render_prompt

_CTX = {
    "grade": "g3",
    "track": "olympiad",
    "level": 4,
    "topic": "fractions",
    "language": "ru",
}


def test_render_prompt_fills_variables_and_examples() -> None:
    """Variables and examples are substituted."""
    text = render_prompt("math_generate.md.j2", **_CTX, examples=["Task A"])

    assert "Grade: g3" in text
    assert "Topic: fractions" in text
    assert "1. Task A" in text
    assert "(no examples)" not in text


def test_render_prompt_empty_examples() -> None:
    """Empty examples render the placeholder line."""
    text = render_prompt("math_generate.md.j2", **_CTX, examples=[])

    assert "(no examples)" in text


def test_render_prompt_missing_variable_raises() -> None:
    """A missing variable raises instead of rendering empty."""
    with pytest.raises(UndefinedError):
        render_prompt("math_generate.md.j2", grade="g3")

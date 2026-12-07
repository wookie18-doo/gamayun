from typing import Any

import pytest
from pydantic import ValidationError

from app.services.subjects.math import MathModule

_GOOD: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {
    "numeric": ({"question": "How many?"}, {"value": "7/12"}),
    "expression": ({"expression": "2+3*4"}, {"value": "-3,5"}),
    "combinatorics": ({"question": "Ways?"}, {"value": 24}),
    "logic": ({"question": "Who lies?"}, {"items": ["Ann", "Bob"]}),
    "partition": (
        {
            "cells": [[1, 1], [1, 1]],
            "parts": 2,
            "constraints": [{"type": "equal_area"}],
        },
        {"assignment": [[0, 0], [1, 1]]},
    ),
    "geometry": (
        {"question": "Area?", "figure": {"shape": "square", "side": 3}},
        {"value": "9", "unit": "cm2"},
    ),
}

_BAD_BODY: dict[str, dict[str, Any]] = {
    "numeric": {"question": ""},
    "expression": {},
    "combinatorics": {"question": "Ways?", "extra": 1},
    "logic": {"question": None},
    "partition": {"cells": [[1, 1], [1]], "parts": 2, "constraints": [{}]},
    "geometry": {"figure": {}},
}

_BAD_ANSWER: dict[str, dict[str, Any]] = {
    "numeric": {"value": "abc"},
    "expression": {"value": "  "},
    "combinatorics": {"value": -1},
    "logic": {"text": "a", "items": ["a"]},
    "partition": {"assignment": []},
    "geometry": {"value": "1.5/2"},
}


def test_every_kind_has_body_and_answer_schema() -> None:
    """Every kind has body and answer schema."""
    assert set(MathModule.kinds) == set(MathModule.answers) == set(_GOOD)


@pytest.mark.parametrize("kind", sorted(_GOOD))
def test_good_data_validates(kind: str) -> None:
    """Good data validates."""
    body, answer = _GOOD[kind]

    parsed_body = MathModule.kinds[kind].model_validate(body)
    parsed_answer = MathModule.answers[kind].model_validate(answer)

    dumped_body = parsed_body.model_dump(mode="json", exclude_none=True)
    dumped_answer = parsed_answer.model_dump(mode="json", exclude_none=True)
    assert dumped_body == body
    assert dumped_answer == answer
    assert MathModule.kinds[kind].model_validate(dumped_body) == parsed_body
    assert MathModule.answers[kind].model_validate(dumped_answer) == parsed_answer


@pytest.mark.parametrize("kind", sorted(_BAD_BODY))
def test_bad_body_rejected(kind: str) -> None:
    """Bad body rejected."""
    with pytest.raises(ValidationError):
        MathModule.kinds[kind].model_validate(_BAD_BODY[kind])


@pytest.mark.parametrize("kind", sorted(_BAD_ANSWER))
def test_bad_answer_rejected(kind: str) -> None:
    """Bad answer rejected."""
    with pytest.raises(ValidationError):
        MathModule.answers[kind].model_validate(_BAD_ANSWER[kind])


def test_logic_answer_needs_one_of_text_or_items() -> None:
    """Logic answer needs one of text or items."""
    with pytest.raises(ValidationError):
        MathModule.answers["logic"].model_validate({})

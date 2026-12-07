import json

import pytest
from pydantic import ValidationError

from app.services.content.generation_service import _prompt_batch
from app.services.subjects.math import MathModule


def _kinds(*codes: str) -> dict:
    return {code: MathModule.kinds[code] for code in codes}


def test_schema_spells_out_the_body_and_answer_fields() -> None:
    """The model is shown the real fields, not a free-form object."""
    schema = _prompt_batch(_kinds("numeric"), MathModule.answers, 5)

    text = json.dumps(schema.model_json_schema())

    assert '"question"' in text
    assert '"value"' in text


def test_empty_body_is_rejected() -> None:
    """An item with an empty body cannot pass the schema."""
    schema = _prompt_batch(_kinds("numeric"), MathModule.answers, 5)

    with pytest.raises(ValidationError):
        schema.model_validate(
            {
                "exercises": [
                    {
                        "task_type_code": "numeric",
                        "body": {},
                        "answer": {},
                        "solution": "",
                    }
                ]
            }
        )


def test_several_kinds_are_told_apart_by_task_type_code() -> None:
    """Each item is checked against the schema of its own task type."""
    schema = _prompt_batch(_kinds("numeric", "expression"), MathModule.answers, 5)

    batch = schema.model_validate(
        {
            "exercises": [
                {
                    "task_type_code": "expression",
                    "body": {"expression": "23 * 3"},
                    "answer": {"value": "69"},
                    "solution": "69",
                }
            ]
        }
    )

    assert batch.model_dump()["exercises"][0]["body"] == {"expression": "23 * 3"}


def test_more_items_than_requested_are_rejected() -> None:
    """The batch is capped at the requested count."""
    schema = _prompt_batch(_kinds("numeric"), MathModule.answers, 1)
    item = {
        "task_type_code": "numeric",
        "body": {"question": "2+2?"},
        "answer": {"value": "4"},
        "solution": "4",
    }

    with pytest.raises(ValidationError):
        schema.model_validate({"exercises": [item, item]})

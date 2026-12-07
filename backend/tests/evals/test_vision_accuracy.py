"""Accuracy of the vision check on the family's own photos; run by hand.

    GAMAYUN_EVALS_DATASET=/path/cases.jsonl OPENROUTER_API_KEY=... \
        uv run pytest tests/evals -m evals -s
"""

import os
import uuid
from pathlib import Path

import pytest

from app.config.settings import settings
from app.db.sql.models.enums import ExerciseOrigin, Grade, Language
from app.db.sql.models.exercise import Exercise
from app.libs.llm.factory import build_llm
from app.services.checking.schemas import VisionCheckResponse
from app.services.subjects.base import ExtractedAnswer, SubmissionInput
from app.services.subjects.math import MathModule
from app.services.subjects.prompts import render_prompt
from tests.evals.loader import load_cases
from tests.evals.metrics import EvalRecord, evaluate

pytestmark = pytest.mark.evals


@pytest.mark.skipif(
    not os.environ.get("GAMAYUN_EVALS_DATASET"), reason="set GAMAYUN_EVALS_DATASET"
)
async def test_vision_check_accuracy_by_threshold() -> None:
    """Prints agreement and coverage per confidence threshold."""
    cases = load_cases(Path(os.environ["GAMAYUN_EVALS_DATASET"]))
    llm = build_llm(settings)
    module = MathModule()
    records: list[EvalRecord] = []
    for case in cases:
        assignment_id = uuid.uuid4()
        system = render_prompt(
            "vision_check.md.j2",
            tasks=[
                {
                    "assignment_id": assignment_id,
                    "number": 1,
                    "subject": "math",
                    "text": case.question,
                    "answer_format": "numeric",
                }
            ],
        )
        response = await llm.complete_json(
            model=settings.llm_model_check,
            system=system,
            user="Read the solution on the attached photo.",
            schema=VisionCheckResponse,
            images=[case.photo.read_bytes()],
            purpose="eval.check",
        )
        read = next(
            (item for item in response.results if item.assignment_id == assignment_id),
            None,
        )
        extracted = ExtractedAnswer(
            readable=bool(read and read.readable),
            extracted_answer=read.extracted_answer if read else None,
            confidence=read.confidence if read else None,
        )
        exercise = Exercise(
            **{
                "id": uuid.uuid4(),
                "subject_id": 1,
                "task_type_id": 1,
                "grade": Grade.G2,
                "language": Language.RU,
                "origin": ExerciseOrigin.BOOK,
                "level": 1,
                "body": {"question": case.question},
                "answer": {"value": case.answer},
                "hints": [],
            }
        )
        checked = await module.check(
            exercise,
            SubmissionInput(
                assignment_id=assignment_id,
                exercise_id=exercise.id,
                extracted=extracted,
            ),
        )
        records.append(EvalRecord(checked.result, checked.confidence, case.parent_result))
    for report in evaluate(records):
        print(report)  # noqa: T201
    assert records

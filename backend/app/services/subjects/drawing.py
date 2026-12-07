from typing import ClassVar, Literal

from pydantic import Field

from app.db.sql.models.enums import CheckMode
from app.db.sql.models.exercise import Exercise
from app.services.errors import ValidationError
from app.services.subjects.base import (
    CheckResult,
    ExerciseAnswer,
    ExerciseBody,
    ExerciseDraft,
    GenerateRequest,
    SubmissionInput,
    TaskCard,
)

_INSTRUCTION = {
    "ru": "Нарисуй такой же рисунок на бумаге.",
    "sl": "Nariši enako sliko na papir.",
    "en": "Draw the same picture on paper.",
}


class DrawingBody(ExerciseBody):
    """A picture to copy, shown from the exercise's media."""

    translatable_fields: ClassVar[tuple[str, ...]] = ("instruction",)

    title: str = Field(min_length=1, max_length=200)
    instruction: str = Field(default="", max_length=500)


class DrawingModule:
    """Subject module for drawing; pictures come from the uploaded library."""

    code: ClassVar[str] = "drawing"
    kinds: ClassVar[dict[str, type[ExerciseBody]]] = {"copy_picture": DrawingBody}
    answers: ClassVar[dict[str, type[ExerciseAnswer]]] = {}
    submission_kind: ClassVar[Literal["photo", "voice"]] = "photo"
    check_mode: ClassVar[CheckMode] = CheckMode.PARENT_ONLY

    async def generate(self, req: GenerateRequest) -> ExerciseDraft:
        """
        Refuse: pictures are uploaded by parents, not generated.

        :param req: generation request.
        :raises ValidationError: always.
        """
        raise ValidationError("drawing tasks come from the uploaded picture library")

    def render(self, exercise: Exercise) -> TaskCard:
        """
        Build the neutral task view; the picture comes from the media.

        :param exercise: exercise to show.
        :return: task card with the instruction.
        """
        body = exercise.body
        instruction = body.get("instruction") or _INSTRUCTION.get(
            exercise.language.value, _INSTRUCTION["en"]
        )
        return TaskCard(
            kind=self.code,
            text=f"{body.get('title', '')}\n{instruction}".strip(),
            hint_available=bool(exercise.hints),
        )

    async def check(self, exercise: Exercise, sub: SubmissionInput) -> CheckResult:
        """
        Hand the work to the parent; the AI never judges drawings.

        :param exercise: exercise being solved.
        :param sub: the submission.
        :return: always ``needs_parent``.
        """
        return CheckResult(result="needs_parent")

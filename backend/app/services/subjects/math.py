"""Math subject module: body/answer schemas of the six task kinds."""

import random
import re
from collections.abc import Sequence
from typing import Annotated, Any, ClassVar, Literal, Self

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic import ValidationError as PydanticValidationError

from app.config.settings import LLMSettings
from app.config.settings import settings as app_settings
from app.db.sql.models.enums import CheckMode, Grade
from app.db.sql.models.exercise import Exercise, ExerciseMedia
from app.libs.llm.protocol import LLMClient
from app.services.errors import (
    GenerationRejected,
    ServiceUnavailableError,
    ValidationError,
)
from app.services.subjects.base import (
    GRID_KIND,
    CheckResult,
    ExerciseAnswer,
    ExerciseBody,
    ExerciseDraft,
    GenerateRequest,
    MediaSpec,
    SubmissionInput,
    TaskCard,
)
from app.services.subjects.math_check import (
    logic_matches,
    normalize_item,
    normalize_number,
    normalize_set,
    normalize_text,
    validate_partition,
)
from app.services.subjects.math_templates import (
    TEMPLATE_VARIANTS,
    TemplateDraft,
    generate_template,
)
from app.services.subjects.prompts import render_prompt

_NUMBER_RE = re.compile(r"-?\d+([.,]\d+)?(/\d+)?")


def _check_number(value: str) -> str:
    """
    Validate a number or fraction written as a string.

    :param value: e.g. ``"12"``, ``"-3,5"`` or ``"7/12"``.
    :raises ValueError: if the string is not a number or has a zero divisor.
    :return: the stripped string.
    """
    value = value.strip()
    if _NUMBER_RE.fullmatch(value) is None:
        raise ValueError(f"not a number or fraction: {value!r}")
    if "/" in value:
        num, den = value.split("/")
        if "." in num or "," in num:
            raise ValueError("fraction parts must be integers")
        if int(den) == 0:
            raise ValueError("zero denominator")
    return value


class NumericBody(ExerciseBody):
    """A word problem with a single numeric answer."""

    translatable_fields: ClassVar[tuple[str, ...]] = ("question",)

    question: str = Field(min_length=1)


class NumericAnswer(ExerciseAnswer):
    """A number, decimal or fraction written as a string."""

    value: str

    @field_validator("value")
    @classmethod
    def _valid_number(cls, value: str) -> str:
        """
        Validate the value as a number or fraction.

        :param value: raw string.
        :return: the stripped string.
        """
        return _check_number(value)


class _NumbersAnswer(ExerciseAnswer):
    """One number or fraction, or several that must all be given."""

    value: str | None = None
    items: list[str] | None = Field(default=None, min_length=1)

    @staticmethod
    def _check_one(raw: str) -> str:
        """
        Validate one answer; numeric types accept numbers and fractions only.

        :param raw: raw string.
        :return: the stripped string.
        """
        return _check_number(raw)

    @field_validator("value")
    @classmethod
    def _valid_value(cls, value: str | None) -> str | None:
        """
        Validate the value with the rule of the answer type.

        :param value: raw string or ``None``.
        :return: the stripped string or ``None``.
        """
        return None if value is None else cls._check_one(value)

    @field_validator("items")
    @classmethod
    def _valid_items(cls, items: list[str] | None) -> list[str] | None:
        """
        Validate every item with the rule of the answer type.

        :param items: raw strings or ``None``.
        :return: the stripped strings or ``None``.
        """
        return None if items is None else [cls._check_one(item) for item in items]

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        """
        Require exactly one of ``value`` and ``items``.

        :raises ValueError: if both or neither are given.
        :return: the validated model.
        """
        if (self.value is None) == (self.items is None):
            raise ValueError("give exactly one of value and items")
        return self


class ExpressionAnswer(_NumbersAnswer):
    """
    A number or a short text, or several that must all be given.

    Books file prose puzzles as expressions, so the answer may be text such as
    ``x = 28``; a non-numeric answer is checked by the parent.
    """

    @staticmethod
    def _check_one(raw: str) -> str:
        """
        Accept any non-blank text.

        :param raw: raw string.
        :raises ValueError: if it is blank.
        :return: the stripped string.
        """
        text = raw.strip()
        if not text:
            raise ValueError("the answer must not be blank")
        return text


class ExpressionBody(ExerciseBody):
    """An expression to evaluate."""

    expression: str = Field(min_length=1)


class CombinatoricsBody(ExerciseBody):
    """A counting problem."""

    translatable_fields: ClassVar[tuple[str, ...]] = ("question",)

    question: str = Field(min_length=1)


class CombinatoricsAnswer(ExerciseAnswer):
    """A non-negative integer count, or several that must all be given."""

    value: int | None = Field(default=None, ge=0)
    items: list[Annotated[int, Field(ge=0)]] | None = Field(
        default=None, min_length=1
    )

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        """
        Require exactly one of ``value`` and ``items``.

        :raises ValueError: if both or neither are given.
        :return: the validated model.
        """
        if (self.value is None) == (self.items is None):
            raise ValueError("give exactly one of value and items")
        return self


class LogicBody(ExerciseBody):
    """A free-form logic problem."""

    translatable_fields: ClassVar[tuple[str, ...]] = ("question",)

    question: str = Field(min_length=1)


class LogicAnswer(ExerciseAnswer):
    """A text answer or a set of acceptable items."""

    translatable_fields: ClassVar[tuple[str, ...]] = ("text", "items")

    text: str | None = Field(default=None, min_length=1)
    items: list[str] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _exactly_one(self) -> LogicAnswer:
        """
        Require exactly one of ``text`` and ``items``.

        :raises ValueError: if both or neither are given.
        :return: the validated model.
        """
        if (self.text is None) == (self.items is None):
            raise ValueError("give exactly one of text and items")
        return self


class PartitionBody(ExerciseBody):
    """A grid to cut or fill by constraints."""

    translatable_fields: ClassVar[tuple[str, ...]] = ("question",)

    question: str | None = Field(default=None, min_length=1)
    cells: list[list[int]] = Field(min_length=1)
    parts: int = Field(ge=2)
    constraints: list[dict[str, Any]] = Field(min_length=1)

    @field_validator("cells")
    @classmethod
    def _rectangular(cls, cells: list[list[int]]) -> list[list[int]]:
        """
        Require a non-empty rectangular grid.

        :param cells: grid rows.
        :raises ValueError: if rows are empty or of different length.
        :return: the grid.
        """
        if not cells[0] or any(len(row) != len(cells[0]) for row in cells):
            raise ValueError("cells must be a non-empty rectangular grid")
        return cells


class PartitionAnswer(ExerciseAnswer):
    """A canonical example: part index of every cell."""

    assignment: list[list[int]] = Field(min_length=1)


class GeometryBody(ExerciseBody):
    """A geometry problem with an optional figure description."""

    translatable_fields: ClassVar[tuple[str, ...]] = ("question",)

    question: str = Field(min_length=1)
    figure: dict[str, Any] | None = None


class GeometryAnswer(_NumbersAnswer):
    """A number or fraction, or several, with an optional unit."""

    unit: str | None = None


class MathModule:
    """Subject module for math tasks."""

    code: ClassVar[str] = "math"
    kinds: ClassVar[dict[str, type[ExerciseBody]]] = {
        "numeric": NumericBody,
        "expression": ExpressionBody,
        "combinatorics": CombinatoricsBody,
        "logic": LogicBody,
        "partition": PartitionBody,
        "geometry": GeometryBody,
    }
    answers: ClassVar[dict[str, type[ExerciseAnswer]]] = {
        "numeric": NumericAnswer,
        "expression": ExpressionAnswer,
        "combinatorics": CombinatoricsAnswer,
        "logic": LogicAnswer,
        "partition": PartitionAnswer,
        "geometry": GeometryAnswer,
    }
    submission_kind: ClassVar[Literal["photo", "voice"]] = "photo"
    check_mode: ClassVar[CheckMode] = CheckMode.AUTO

    def __init__(
        self, llm: LLMClient | None = None, settings: LLMSettings | None = None
    ) -> None:
        """
        Create the module.

        :param llm: client for stories and logic tasks; without it template
            kinds use plain skeleton texts and ``logic`` is unavailable.
        :param settings: model names; the application settings by default.
        """
        self.llm = llm
        self.settings: LLMSettings = settings or app_settings

    async def generate(self, req: GenerateRequest) -> ExerciseDraft:
        """
        Generate an exercise draft.

        Numbers and the answer of template kinds come from code; the LLM only
        writes the story. ``logic`` tasks are verified by an independent solve.

        :param req: generation request.
        :raises ValidationError: for an unsupported task type.
        :raises ServiceUnavailableError: for ``logic`` without an LLM client.
        :raises GenerationRejected: if the independent solve disagrees.
        :return: the draft.
        """
        kind = req.task_type_code
        if kind == "logic":
            return await self._generate_logic(req)
        if kind not in TEMPLATE_VARIANTS:
            raise ValidationError(f"unsupported math task type {kind!r}")
        variant = req.topic_code if req.topic_code in TEMPLATE_VARIANTS[kind] else None
        template = generate_template(
            kind,
            random.Random(req.seed),  # noqa: S311  # not security-related
            _grade_number(req.grade),
            req.level,
            req.track,
            language=req.language,
            variant=variant,
        )
        body = dict(template.body)
        if kind == "partition":
            body["question"] = template.question_skeleton
        elif kind != "expression":
            body["question"] = await self._story(template, req)
        checked = self.kinds[kind].model_validate(body).model_dump(exclude_none=True)
        return ExerciseDraft(
            task_type_code=kind,
            body=checked,
            answer=self.answers[kind]
            .model_validate(template.answer)
            .model_dump(exclude_none=True),
            solution="\n".join(template.solution_steps),
            topic_code=req.topic_code,
            level=req.level,
            grade=req.grade,
            track=req.track,
            language=req.language,
            media=_figure_media(kind, checked),
        )

    def render(
        self,
        exercise: Exercise,
        media: Sequence[ExerciseMedia] = (),
        *,
        hint_available: bool | None = None,
    ) -> TaskCard:
        """
        Build the neutral task view from the stored body.

        :param exercise: exercise to show.
        :param media: media rows of the exercise.
        :param hint_available: override; defaults to "exercise has hints".
        :return: task card.
        """
        body = exercise.body
        text = body.get("question") or body.get("expression") or ""
        if "cells" in body:
            text = f"{text}\n{self._grid_text(body['cells'])}".strip()
        return TaskCard(
            kind=self.code,
            text=str(text),
            images=[
                m.storage_key
                for m in sorted(media, key=lambda m: m.position)
                if not m.is_answer
            ],
            hint_available=(
                bool(exercise.hints) if hint_available is None else hint_available
            ),
        )

    async def check(self, exercise: Exercise, sub: SubmissionInput) -> CheckResult:
        """
        Compare the extracted answer with the stored one.

        :param exercise: exercise being solved.
        :param sub: submission with the answer read by the vision model.
        :return: ``unreadable`` without a readable answer, ``needs_parent`` if
            the answer cannot be compared, else ``correct`` or ``incorrect``.
        """
        extracted = sub.extracted
        if (
            extracted is None
            or not extracted.readable
            or not (extracted.extracted_answer or "").strip()
        ):
            return CheckResult(
                result="unreadable",
                confidence=extracted.confidence if extracted else None,
                work_summary=extracted.work_summary if extracted else None,
            )
        text = str(extracted.extracted_answer)
        result, details = self._compare(exercise, text)
        return CheckResult(
            result=result,
            confidence=extracted.confidence,
            extracted_answer=text,
            work_summary=extracted.work_summary,
            error_location=extracted.error_location,
            details=details,
        )

    def _compare(
        self, exercise: Exercise, text: str
    ) -> tuple[Literal["correct", "incorrect", "needs_parent"], dict[str, Any]]:
        """
        Compare an answer text with the stored answer by the task kind.

        :param exercise: exercise being solved.
        :param text: extracted answer.
        :return: verdict and details with the normalized values.
        """
        body, answer = exercise.body, exercise.answer
        if "cells" in body:
            verdict = validate_partition(body, text)
            if verdict == "unparsable":
                return "needs_parent", {"mode": "partition", "reason": "unparsable"}
            ok = verdict == "valid"
            return _verdict(ok), {"mode": "partition", "verdict": verdict}
        if reason := _parent_only_reason(body, answer):
            return "needs_parent", {"reason": reason}
        stored = answer or {}
        if "value" in stored:
            return _compare_number(str(stored["value"]), text)
        if "items" in stored or "text" in stored:
            return _compare_logic(stored, text)
        return "needs_parent", {"reason": "unknown answer shape"}

    async def _story(self, template: TemplateDraft, req: GenerateRequest) -> str:
        """
        Ask the LLM for a story around the fixed numbers.

        :param template: computed task.
        :param req: generation request.
        :return: story text keeping all numbers; the plain skeleton if the
            LLM failed twice to keep them or is not configured.
        """
        if self.llm is None:
            return template.question_skeleton
        system = render_prompt(
            "math_story.md.j2",
            grade=req.grade.value,
            level=req.level,
            kind=template.kind,
            language=req.language.value,
            numbers=template.required_numbers,
            note=req.note,
            hint=req.hint,
            examples=req.examples,
        )
        for _ in range(2):
            story = await self.llm.complete_json(
                model=self.settings.llm_model_generate,
                system=system,
                user=template.question_skeleton,
                schema=StoryText,
                purpose="math.story",
                family_id=req.family_id,
            )
            if _keeps_numbers(story.question, template.required_numbers):
                return story.question.strip()
        return template.question_skeleton

    async def _generate_logic(self, req: GenerateRequest) -> ExerciseDraft:
        """
        Generate a logic task and verify its answer with a second model.

        :param req: generation request.
        :raises ServiceUnavailableError: without an LLM client.
        :raises GenerationRejected: on a malformed candidate or a mismatch.
        :return: the draft.
        """
        if self.llm is None:
            raise ServiceUnavailableError("logic tasks need an LLM client")
        system = render_prompt(
            "math_logic_generate.md.j2",
            grade=req.grade.value,
            track=req.track.value,
            level=req.level,
            topic=req.topic_code or "any",
            language=req.language.value,
            note=req.note,
            hint=req.hint,
            examples=req.examples,
        )
        candidate = await self.llm.complete_json(
            model=self.settings.llm_model_generate,
            system=system,
            user="Write the task.",
            schema=LogicCandidate,
            purpose="math.logic.generate",
            family_id=req.family_id,
        )
        try:
            answer = LogicAnswer(
                text=candidate.answer_text, items=candidate.answer_items
            )
            body = LogicBody(question=candidate.question)
        except PydanticValidationError as exc:
            raise GenerationRejected("malformed logic candidate") from exc
        solved = await self.llm.complete_json(
            model=self.settings.llm_model_check,
            system=render_prompt(
                "math_logic_solve.md.j2",
                grade=req.grade.value,
                language=req.language.value,
            ),
            user=body.question,
            schema=LogicSolution,
            purpose="math.logic.solve",
            family_id=req.family_id,
        )
        stored = answer.model_dump(exclude_none=True)
        if not logic_matches(stored, solved.answer):
            raise GenerationRejected("independent solve disagrees with the answer")
        return ExerciseDraft(
            task_type_code="logic",
            body=body.model_dump(),
            answer=stored,
            solution=candidate.solution,
            hints=candidate.hints,
            topic_code=req.topic_code,
            level=req.level,
            grade=req.grade,
            track=req.track,
            language=req.language,
        )

    @staticmethod
    def _grid_text(cells: list[list[Any]]) -> str:
        """
        Draw a grid as text rows.

        :param cells: grid rows.
        :return: rows joined by newlines.
        """
        return "\n".join(" ".join(str(c) for c in row) for row in cells)


class StoryText(BaseModel):
    """Structured output of the story call."""

    question: str = Field(min_length=1)


class LogicCandidate(BaseModel):
    """Structured output of the logic generation call."""

    question: str = Field(min_length=1)
    answer_text: str | None = None
    answer_items: list[str] | None = None
    solution: str | None = None
    hints: list[str] = Field(default_factory=list)


class LogicSolution(BaseModel):
    """Structured output of the independent solving call."""

    answer: str
    solution: str | None = None


def _grade_number(grade: Grade) -> int:
    """
    Map a school grade to the range templates support.

    :param grade: grade of the request.
    :return: number between 2 and 5.
    """
    digits = "".join(ch for ch in grade.value if ch.isdigit())
    return min(5, max(2, int(digits))) if digits else 2


def _keeps_numbers(text: str, numbers: Sequence[str]) -> bool:
    """
    Check that every fixed number appears in the text.

    :param text: story text.
    :param numbers: numbers written as digits.
    :return: whether all of them are present as whole numbers.
    """
    plain = re.sub(r"(?<=\d)[\s\u00a0](?=\d{3}(?!\d))", "", text)
    return all(re.search(rf"(?<!\d){n}(?!\d)", plain) for n in numbers)


def _verdict(ok: bool) -> Literal["correct", "incorrect"]:
    """
    Name a boolean verdict.

    :param ok: whether the answer is right.
    :return: ``correct`` or ``incorrect``.
    """
    return "correct" if ok else "incorrect"


def _compare_number(
    stored: str, text: str
) -> tuple[Literal["correct", "incorrect", "needs_parent"], dict[str, Any]]:
    """
    Compare numbers after normalization.

    :param stored: stored answer value.
    :param text: extracted answer.
    :return: verdict and details; ``needs_parent`` if a side is not a number.
    """
    want, got = normalize_number(stored), normalize_number(text)
    details = {
        "mode": "number",
        "expected": str(want),
        "extracted": str(got),
    }
    if want is None or got is None:
        return "needs_parent", details
    return _verdict(want == got), details


def _compare_logic(
    answer: dict[str, Any], text: str
) -> tuple[Literal["correct", "incorrect"], dict[str, Any]]:
    """
    Compare a free-form answer as a set, a number or a text.

    :param answer: stored ``LogicAnswer`` data.
    :param text: extracted answer.
    :return: verdict and details with the normalized values.
    """
    if answer.get("items") is not None:
        details: dict[str, Any] = {
            "mode": "set",
            "expected": sorted(str(normalize_item(str(i))) for i in answer["items"]),
            "extracted": sorted(str(i) for i in normalize_set(text)),
        }
    elif normalize_number(str(answer["text"])) is not None:
        details = {
            "mode": "number",
            "expected": str(normalize_number(str(answer["text"]))),
            "extracted": str(normalize_number(text)),
        }
    else:
        details = {
            "mode": "text",
            "expected": normalize_text(str(answer["text"])),
            "extracted": normalize_text(text),
        }
    return _verdict(logic_matches(answer, text)), details


def _is_numeric_answer(answer: dict[str, Any]) -> bool:
    """
    Tell whether every stored answer is a number or fraction.

    :param answer: stored answer with ``value`` or ``items``.
    :return: True if each one reads as a number.
    """
    values = [answer["value"]] if "value" in answer else answer.get("items") or []
    return all(normalize_number(str(item)) is not None for item in values)


def _parent_only_reason(body: dict[str, Any], answer: dict[str, Any] | None) -> str:
    """
    Explain why a submission cannot be compared automatically, if it cannot.

    :param body: exercise body.
    :param answer: stored answer.
    :return: the reason, or an empty string if the answer can be compared.
    """
    if not answer:
        return "no stored answer"
    if "expression" in body and not _is_numeric_answer(answer):
        return "text answer to an expression"
    return ""


def _figure_media(kind: str, body: dict[str, Any]) -> list[MediaSpec]:
    """
    Ask for the picture of a task's figure, if it has one.

    :param kind: task type code.
    :param body: validated body.
    :return: a grid picture for partition tasks, nothing for other types.
    """
    if kind != "partition":
        return []
    numbers = any(item.get("type") == "sum_each" for item in body["constraints"])
    return [
        MediaSpec(kind=GRID_KIND, spec={"cells": body["cells"], "numbers": numbers})
    ]


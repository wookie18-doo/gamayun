"""Subject module protocol and the neutral DTOs it exchanges."""

from collections.abc import Mapping
from typing import Any, ClassVar, Literal, Protocol, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.db.sql.models.enums import CheckMode, Grade, Language, Track
from app.db.sql.models.exercise import Exercise


class ExerciseBody(BaseModel):
    """Base class of ``exercise.body`` schemas."""

    model_config = ConfigDict(extra="forbid")

    translatable_fields: ClassVar[tuple[str, ...]] = ()

    def translatable_texts(self) -> dict[str, str]:
        """
        Collect the human-language texts of the body.

        :return: ``{key: text}``; list items use ``"<field>.<index>"`` keys.
        """
        return collect_texts(self, self.translatable_fields)

    def with_translated(self, mapping: Mapping[str, str]) -> Self:
        """
        Build a copy with some texts replaced.

        :param mapping: ``{key: text}`` as returned by ``translatable_texts``.
        :return: the validated copy.
        """
        return apply_translated(self, mapping)


class ExerciseAnswer(BaseModel):
    """Base class of ``exercise.answer`` schemas."""

    model_config = ConfigDict(extra="forbid")

    translatable_fields: ClassVar[tuple[str, ...]] = ()

    def translatable_texts(self) -> dict[str, str]:
        """
        Collect the human-language texts of the answer.

        :return: ``{key: text}``; list items use ``"<field>.<index>"`` keys.
        """
        return collect_texts(self, self.translatable_fields)

    def with_translated(self, mapping: Mapping[str, str]) -> Self:
        """
        Build a copy with some texts replaced.

        :param mapping: ``{key: text}`` as returned by ``translatable_texts``.
        :return: the validated copy.
        """
        return apply_translated(self, mapping)


class MediaSpec(BaseModel):
    """Description of a picture a generated exercise needs."""

    kind: str
    spec: dict[str, Any] = Field(default_factory=dict)


class GenerateRequest(BaseModel):
    """Input of ``SubjectModule.generate``."""

    task_type_code: str
    topic_code: str | None = None
    topic_id: int | None = None
    grade: Grade
    track: Track
    level: int = Field(ge=1, le=10)
    language: Language
    hint: str | None = None
    note: str | None = None
    seed_exercise: Exercise | None = None
    family_id: UUID | None = None
    seed: int | None = None
    examples: list[str] = Field(default_factory=list)

    model_config = ConfigDict(arbitrary_types_allowed=True)


class ExerciseDraft(BaseModel):
    """A generated exercise not yet stored."""

    task_type_code: str
    body: dict[str, Any]
    answer: dict[str, Any] | None = None
    solution: str | None = None
    hints: list[str] = Field(default_factory=list)
    topic_code: str | None = None
    level: int = Field(ge=1, le=10)
    grade: Grade
    track: Track
    language: Language
    media: list[MediaSpec] = Field(default_factory=list)


class TaskCard(BaseModel):
    """Channel-neutral view of a task shown to a child."""

    kind: str
    text: str
    images: list[str] = Field(default_factory=list)
    hint_available: bool = False


class SubmissionInput(BaseModel):
    """What a child handed in for a task."""

    assignment_id: UUID
    exercise_id: UUID
    files: list[bytes] = Field(default_factory=list)
    transcript: str | None = None
    extracted: ExtractedAnswer | None = None


class CheckResult(BaseModel):
    """Outcome of checking one submission."""

    result: Literal["correct", "incorrect", "unreadable", "needs_parent"]
    confidence: float | None = Field(default=None, ge=0, le=1)
    extracted_answer: str | None = None
    work_summary: str | None = None
    error_location: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class SubjectModule(Protocol):
    """One school subject: generation, rendering and checking of tasks."""

    code: ClassVar[str]
    kinds: ClassVar[dict[str, type[ExerciseBody]]]
    submission_kind: ClassVar[Literal["photo", "voice"]]
    check_mode: ClassVar[CheckMode]

    async def generate(self, req: GenerateRequest) -> ExerciseDraft:
        """
        Generate an exercise draft.

        :param req: generation request.
        """

    def render(self, exercise: Exercise) -> TaskCard:
        """
        Build the neutral task view.

        :param exercise: exercise to show.
        """

    async def check(self, exercise: Exercise, sub: SubmissionInput) -> CheckResult:
        """
        Check a submission.

        :param exercise: exercise being solved.
        :param sub: what the child handed in.
        """


def collect_texts(model: BaseModel, fields: tuple[str, ...]) -> dict[str, str]:
    """
    Read the non-empty text values of the given fields.

    :param model: body or answer instance.
    :param fields: names of text fields or fields holding lists of texts.
    :return: ``{key: text}``; list items use ``"<field>.<index>"`` keys.
    """
    texts: dict[str, str] = {}
    for field in fields:
        value = getattr(model, field)
        if isinstance(value, str) and value.strip():
            texts[field] = value
        elif isinstance(value, list):
            for index, item in enumerate(value):
                if isinstance(item, str) and item.strip():
                    texts[f"{field}.{index}"] = item
    return texts


def apply_translated[ModelT: BaseModel](
    model: ModelT, mapping: Mapping[str, str]
) -> ModelT:
    """
    Replace texts in a model and validate the result.

    :param model: body or answer instance.
    :param mapping: ``{key: text}`` with keys as in ``collect_texts``.
    :return: a new validated instance of the same class.
    """
    data = model.model_dump(exclude_unset=True)
    for key, text in mapping.items():
        field, _, index = key.partition(".")
        if index:
            data[field][int(index)] = text
        else:
            data[field] = text
    return type(model).model_validate(data)


class ExtractedAnswer(BaseModel):
    """What the vision model read from a submission."""

    readable: bool
    extracted_answer: str | None = None
    work_summary: str | None = None
    error_location: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)


SubmissionInput.model_rebuild()

GRID_KIND = "grid"


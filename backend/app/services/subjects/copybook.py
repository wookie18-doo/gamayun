import random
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
    MediaSpec,
    SubmissionInput,
    TaskCard,
)

SAMPLE_KIND = "copybook_sample"
LINES_MAX = 8
_ALPHABETS = {
    "ru": ("аоуиэыяюеёмлнрпктвсдбгзжшчщхцфйьъ", "аоуиэыяюеё"),
    "sl": ("aeiouvmlnrpktsdbgzhjčšžcf", "aeiou"),
    "en": ("aeioumlnrpktvsdbgzhjcf", "aeiou"),
}
_WORDS = {
    "ru": ("мама", "папа", "дом", "кот", "лето", "река", "школа", "книга", "сад", "рыба"),
    "sl": ("mama", "ata", "hiša", "muca", "poletje", "reka", "šola", "knjiga", "vrt", "riba"),
    "en": ("mum", "dad", "home", "cat", "summer", "river", "school", "book", "garden", "fish"),
}
_INSTRUCTION = {
    "ru": "Напиши в тетради по образцу ({lines} стр.): {text}",
    "sl": "Napiši v zvezek po vzorcu ({lines} vr.): {text}",
    "en": "Copy this into your notebook ({lines} lines): {text}",
}
_BASE_LINES = 2


class CopybookBody(ExerciseBody):
    """What to copy and how many lines to write."""

    text: str = Field(min_length=1, max_length=60)
    lines: int = Field(default=_BASE_LINES, ge=1, le=LINES_MAX)


class CopybookModule:
    """Subject module for handwriting practice; only the parent checks it."""

    code: ClassVar[str] = "copybook"
    kinds: ClassVar[dict[str, type[ExerciseBody]]] = {
        "letter": CopybookBody,
        "joining": CopybookBody,
        "word": CopybookBody,
    }
    answers: ClassVar[dict[str, type[ExerciseAnswer]]] = {}
    submission_kind: ClassVar[Literal["photo", "voice"]] = "photo"
    check_mode: ClassVar[CheckMode] = CheckMode.PARENT_ONLY

    async def generate(self, req: GenerateRequest) -> ExerciseDraft:
        """
        Pick the content of a copybook task and describe its sample picture.

        The sample image itself is drawn later from the returned media spec.

        :param req: generation request.
        :raises ValidationError: for an unsupported task type.
        :return: the draft with one ``copybook_sample`` media spec.
        """
        kind = req.task_type_code
        if kind not in self.kinds:
            raise ValidationError(f"unsupported copybook task type {kind!r}")
        rng = random.Random(req.seed)  # noqa: S311  # not security-related
        language = req.language.value
        text = self._content(kind, language, req.level, rng)
        lines = _BASE_LINES + (1 if req.level > 5 else 0)  # noqa: PLR2004
        return ExerciseDraft(
            task_type_code=kind,
            body=CopybookBody(text=text, lines=lines).model_dump(mode="json"),
            answer=None,
            solution=None,
            hints=[],
            topic_code=req.topic_code,
            level=req.level,
            grade=req.grade,
            track=req.track,
            language=req.language,
            media=[
                MediaSpec(
                    kind=SAMPLE_KIND,
                    spec={"text": text, "lines": lines, "language": language},
                )
            ],
        )

    def render(self, exercise: Exercise) -> TaskCard:
        """
        Build the neutral task view; the sample picture comes from the media.

        :param exercise: exercise to show.
        :return: task card with the instruction in the exercise's language.
        """
        body = exercise.body
        template = _INSTRUCTION.get(exercise.language.value, _INSTRUCTION["en"])
        return TaskCard(
            kind=self.code,
            text=template.format(text=body["text"], lines=body.get("lines", _BASE_LINES)),
            hint_available=bool(exercise.hints),
        )

    async def check(self, exercise: Exercise, sub: SubmissionInput) -> CheckResult:
        """
        Hand the work to the parent; the AI never judges handwriting.

        :param exercise: exercise being solved.
        :param sub: the submission.
        :return: always ``needs_parent``.
        """
        return CheckResult(result="needs_parent")

    @staticmethod
    def _content(kind: str, language: str, level: int, rng: random.Random) -> str:
        letters, vowels = _ALPHABETS.get(language, _ALPHABETS["en"])
        reach = min(len(letters), 6 + level * 3)
        if kind == "letter":
            char = letters[rng.randrange(reach)]
            return f"{char.upper()}{char}"
        if kind == "joining":
            consonants = [char for char in letters[:reach] if char not in vowels]
            return rng.choice(consonants or list(letters)) + rng.choice(vowels)
        words = _WORDS.get(language, _WORDS["en"])
        return words[rng.randrange(min(len(words), 3 + level))]

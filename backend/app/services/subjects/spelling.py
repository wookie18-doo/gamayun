import random
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, Field

from app.config.settings import LLMSettings
from app.config.settings import settings as app_settings
from app.db.sql.models.enums import CheckMode
from app.db.sql.models.exercise import Exercise
from app.libs.language.letters import can_build, normalize_word
from app.libs.llm.protocol import LLMClient
from app.services.errors import ServiceUnavailableError, ValidationError
from app.services.language.lexicons import LexiconRegistry
from app.services.subjects.base import (
    CheckResult,
    ExerciseAnswer,
    ExerciseBody,
    ExerciseDraft,
    GenerateRequest,
    SubmissionInput,
    TaskCard,
)
from app.services.subjects.prompts import render_prompt

GAP = "_"
SENTENCE_GAP = "___"
ATTEMPTS = 4
MIN_WORDS_DEFAULT = 3
MIN_SUBWORD_LENGTH = 3
_VOWELS = {"ru": "аеёиоуыэюя", "sl": "aeiou", "en": "aeiou"}
_INSTRUCTIONS: dict[str, dict[str, str]] = {
    "missing_letter": {
        "ru": "Вставь пропущенную букву:",
        "sl": "Vstavi manjkajočo črko:",
        "en": "Fill in the missing letter:",
    },
    "missing_word": {
        "ru": "Вставь пропущенное слово:",
        "sl": "Vstavi manjkajočo besedo:",
        "en": "Fill in the missing word:",
    },
    "anagram": {
        "ru": "Составь слово из букв:",
        "sl": "Sestavi besedo iz črk:",
        "en": "Make a word from the letters:",
    },
    "words_from_word": {
        "ru": "Составь как можно больше слов из букв слова «{word}» (не короче {min} букв):",
        "sl": "Sestavi čim več besed iz črk besede »{word}« (vsaj {min} črke):",
        "en": "Make as many words as you can from the letters of “{word}” ({min}+ letters):",
    },
}


class MissingLetterBody(ExerciseBody):
    """A word with gaps marked by ``_``."""

    text: str = Field(min_length=2)


class MissingLetterAnswer(ExerciseAnswer):
    """The whole word and the letters for the gaps in order."""

    word: str
    letters: list[str] = Field(min_length=1)


class MissingWordBody(ExerciseBody):
    """A sentence with one gap marked by ``___``."""

    sentence: str = Field(min_length=3)


class MissingWordAnswer(ExerciseAnswer):
    """Words that fit the gap."""

    words: list[str] = Field(min_length=1)


class AnagramBody(ExerciseBody):
    """Shuffled letters of a word."""

    letters: str = Field(min_length=3)


class AnagramAnswer(ExerciseAnswer):
    """Words that can be made from the letters."""

    words: list[str] = Field(min_length=1)


class WordsFromWordBody(ExerciseBody):
    """A long word whose letters are used to make shorter words."""

    word: str = Field(min_length=5)
    min_length: int = Field(default=MIN_SUBWORD_LENGTH, ge=2)


class WordsFromWordAnswer(ExerciseAnswer):
    """All permitted words and how many a good solution needs."""

    valid_words: list[str]
    min_words: int = Field(default=MIN_WORDS_DEFAULT, ge=1)


class SpellingProposal(BaseModel):
    """What the LLM proposes for a spelling task."""

    word: str | None = None
    sentence: str | None = None
    missing_word: str | None = None
    candidates: list[str] = Field(default_factory=list)


class SpellingModule:
    """Subject module for spelling tasks."""

    code: ClassVar[str] = "spelling"
    kinds: ClassVar[dict[str, type[ExerciseBody]]] = {
        "missing_letter": MissingLetterBody,
        "missing_word": MissingWordBody,
        "anagram": AnagramBody,
        "words_from_word": WordsFromWordBody,
    }
    answers: ClassVar[dict[str, type[ExerciseAnswer]]] = {
        "missing_letter": MissingLetterAnswer,
        "missing_word": MissingWordAnswer,
        "anagram": AnagramAnswer,
        "words_from_word": WordsFromWordAnswer,
    }
    submission_kind: ClassVar[Literal["photo", "voice"]] = "photo"
    check_mode: ClassVar[CheckMode] = CheckMode.AUTO

    def __init__(
        self,
        llm: LLMClient | None = None,
        lexicons: LexiconRegistry | None = None,
        settings: LLMSettings | None = None,
        *,
        yo_strict: bool = False,
    ) -> None:
        """
        Create the module.

        :param llm: client that proposes words and sentences.
        :param lexicons: dictionaries to validate words and list sub-words.
        :param settings: model names; the application settings by default.
        :param yo_strict: treat ё and е as different letters when comparing.
        """
        self.llm = llm
        self.lexicons = lexicons
        self.settings: LLMSettings = settings or app_settings
        self.yo_strict = yo_strict

    def render(self, exercise: Exercise) -> TaskCard:
        """
        Build the neutral task view from the stored body.

        :param exercise: exercise to show.
        :return: task card with the instruction in the exercise's language.
        """
        body = exercise.body
        language = exercise.language.value
        kind = _kind_of(body)
        template = _INSTRUCTIONS[kind].get(language) or _INSTRUCTIONS[kind]["en"]
        if kind == "missing_letter":
            text = f"{template}\n{body['text']}"
        elif kind == "missing_word":
            text = f"{template}\n{body['sentence']}"
        elif kind == "anagram":
            text = f"{template}\n{' '.join(body['letters'].upper())}"
        else:
            text = template.format(word=body["word"], min=body.get("min_length", 3))
        return TaskCard(
            kind=self.code, text=text, hint_available=bool(exercise.hints)
        )

    async def check(self, exercise: Exercise, sub: SubmissionInput) -> CheckResult:
        """
        Compare the child's written answer with the stored one.

        :param exercise: exercise being solved.
        :param sub: submission with the answer read by the vision model.
        :return: ``unreadable`` without a readable answer, else ``correct`` or
            ``incorrect``; for ``words_from_word`` the details count the words.
        """
        extracted = sub.extracted
        text = (extracted.extracted_answer or "").strip() if extracted else ""
        if extracted is None or not extracted.readable or not text:
            return CheckResult(
                result="unreadable",
                confidence=extracted.confidence if extracted else None,
                work_summary=extracted.work_summary if extracted else None,
            )
        kind = _kind_of(exercise.body)
        if kind == "words_from_word":
            result, details = await self._check_words(exercise, text)
        else:
            result, details = self._check_exact(kind, exercise.answer or {}, text)
        return CheckResult(
            result=result,
            confidence=extracted.confidence,
            extracted_answer=text,
            work_summary=extracted.work_summary,
            error_location=extracted.error_location,
            details=details,
        )

    async def generate(self, req: GenerateRequest) -> ExerciseDraft:
        """
        Generate a spelling exercise draft.

        The LLM proposes words and sentences; code validates them against the
        dictionary, makes the gaps and shuffles, and lists the permitted words.

        :param req: generation request.
        :raises ValidationError: for an unsupported task type or no good proposal.
        :raises ServiceUnavailableError: without an LLM client or a dictionary.
        :return: the draft.
        """
        kind = req.task_type_code
        if kind not in self.kinds:
            raise ValidationError(f"unsupported spelling task type {kind!r}")
        if self.llm is None or self.lexicons is None:
            raise ServiceUnavailableError("spelling generation needs an LLM and a lexicon")
        rng = random.Random(req.seed)  # noqa: S311  # not security-related
        lexicon = self.lexicons.get(req.language)
        low, high = _length_range(kind, req.level)
        for _ in range(ATTEMPTS):
            proposal = await self._propose(req, kind, low, high)
            draft = await self._build(req, kind, proposal, lexicon, rng, low, high)
            if draft is not None:
                return draft
        raise ValidationError(f"no valid {kind} proposal after {ATTEMPTS} attempts")

    def _check_exact(
        self, kind: str, answer: dict[str, Any], text: str
    ) -> tuple[Literal["correct", "incorrect"], dict[str, Any]]:
        given = normalize_word(text, yo_strict=self.yo_strict)
        compact = "".join(given.split())
        accepted = self._accepted(kind, answer)
        ok = given in accepted or compact in accepted
        if kind == "missing_letter" and not ok:
            letters = "".join(answer.get("letters", []))
            ok = compact == normalize_word(letters, yo_strict=self.yo_strict)
        return ("correct" if ok else "incorrect"), {"normalized": given}

    def _accepted(self, kind: str, answer: dict[str, Any]) -> set[str]:
        if kind == "missing_letter":
            return {
                normalize_word(answer.get("word", ""), yo_strict=self.yo_strict),
                *(normalize_word(item, yo_strict=self.yo_strict) for item in answer.get("letters", [])),
            }
        return {
            normalize_word(item, yo_strict=self.yo_strict)
            for item in answer.get("words", [])
        }

    async def _check_words(
        self, exercise: Exercise, text: str
    ) -> tuple[Literal["correct", "incorrect"], dict[str, Any]]:
        body = exercise.body
        answer = exercise.answer or {}
        source = normalize_word(body["word"], yo_strict=self.yo_strict)
        minimum = body.get("min_length", MIN_SUBWORD_LENGTH)
        known = {
            normalize_word(item, yo_strict=self.yo_strict)
            for item in answer.get("valid_words", [])
        }
        lexicon = self.lexicons.get(exercise.language) if self.lexicons else None
        valid: list[str] = []
        invalid: list[str] = []
        for raw in _split_words(text):
            word = normalize_word(raw, yo_strict=self.yo_strict)
            if not word or word in valid or word in invalid:
                continue
            fits = len(word) >= minimum and can_build(source, word) and word != source
            if fits and (word in known or (lexicon and await lexicon.is_initial_form(word))):
                valid.append(word)
            else:
                invalid.append(word)
        enough = len(valid) >= answer.get("min_words", MIN_WORDS_DEFAULT)
        return ("correct" if enough else "incorrect"), {
            "valid": valid,
            "invalid": invalid,
            "valid_count": len(valid),
        }

    async def _propose(
        self, req: GenerateRequest, kind: str, low: int, high: int
    ) -> SpellingProposal:
        assert self.llm is not None
        return await self.llm.complete_json(
            model=self.settings.llm_model_generate,
            system=render_prompt(
                "spelling_generate.md.j2",
                grade=req.grade.value,
                level=req.level,
                language=req.language.value,
                kind=kind,
                min_length=low,
                max_length=high,
                note=req.note or req.hint,
                examples=req.examples,
            ),
            user="Propose the task.",
            schema=SpellingProposal,
            purpose=f"spelling.{kind}",
            family_id=req.family_id,
        )

    async def _build(
        self,
        req: GenerateRequest,
        kind: str,
        proposal: SpellingProposal,
        lexicon: Any,
        rng: random.Random,
        low: int,
        high: int,
    ) -> ExerciseDraft | None:
        if kind == "missing_word":
            return await self._missing_word(req, proposal, lexicon)
        word = normalize_word(proposal.word or "", yo_strict=True)
        if not (low <= len(word) <= high) or not await lexicon.is_initial_form(word):
            return None
        if kind == "missing_letter":
            return self._missing_letter(req, word, rng)
        if kind == "anagram":
            return self._anagram(req, word, rng)
        return await self._words_from_word(req, word, proposal, lexicon)

    def _missing_letter(
        self, req: GenerateRequest, word: str, rng: random.Random
    ) -> ExerciseDraft | None:
        vowels = _VOWELS.get(req.language.value, "")
        positions = [i for i, char in enumerate(word) if char in vowels and i > 0]
        if not positions:
            positions = list(range(1, len(word)))
        gaps = min(len(positions), 2 if req.level >= 6 else 1)  # noqa: PLR2004
        chosen = sorted(rng.sample(positions, gaps))
        shown = "".join(GAP if i in chosen else char for i, char in enumerate(word))
        return self._draft(
            req,
            "missing_letter",
            MissingLetterBody(text=shown),
            MissingLetterAnswer(word=word, letters=[word[i] for i in chosen]),
            solution=word,
        )

    async def _missing_word(
        self, req: GenerateRequest, proposal: SpellingProposal, lexicon: Any
    ) -> ExerciseDraft | None:
        sentence = (proposal.sentence or "").strip()
        missing = normalize_word(proposal.missing_word or "", yo_strict=True)
        if sentence.count(SENTENCE_GAP) != 1 or not missing:
            return None
        if not await lexicon.is_word(missing):
            return None
        return self._draft(
            req,
            "missing_word",
            MissingWordBody(sentence=sentence),
            MissingWordAnswer(words=[missing]),
            solution=sentence.replace(SENTENCE_GAP, missing),
        )

    def _anagram(
        self, req: GenerateRequest, word: str, rng: random.Random
    ) -> ExerciseDraft | None:
        letters = list(word)
        for _ in range(10):
            rng.shuffle(letters)
            if "".join(letters) != word:
                return self._draft(
                    req,
                    "anagram",
                    AnagramBody(letters="".join(letters)),
                    AnagramAnswer(words=[word]),
                    solution=word,
                )
        return None

    async def _words_from_word(
        self,
        req: GenerateRequest,
        word: str,
        proposal: SpellingProposal,
        lexicon: Any,
    ) -> ExerciseDraft | None:
        found = await lexicon.words_from_letters(word, MIN_SUBWORD_LENGTH)
        if not found:
            for candidate in proposal.candidates:
                candidate = normalize_word(candidate, yo_strict=True)
                if (
                    len(candidate) >= MIN_SUBWORD_LENGTH
                    and can_build(word, candidate)
                    and await lexicon.is_initial_form(candidate)
                ):
                    found.add(candidate)
        found.discard(word)
        if len(found) < MIN_WORDS_DEFAULT:
            return None
        minimum = min(MIN_WORDS_DEFAULT + req.level // 2, len(found))
        return self._draft(
            req,
            "words_from_word",
            WordsFromWordBody(word=word),
            WordsFromWordAnswer(valid_words=sorted(found), min_words=minimum),
            solution=", ".join(sorted(found)[:20]),
        )

    @staticmethod
    def _draft(
        req: GenerateRequest,
        kind: str,
        body: ExerciseBody,
        answer: ExerciseAnswer,
        *,
        solution: str,
    ) -> ExerciseDraft:
        return ExerciseDraft(
            task_type_code=kind,
            body=body.model_dump(mode="json"),
            answer=answer.model_dump(mode="json"),
            solution=solution,
            hints=[],
            topic_code=req.topic_code,
            level=req.level,
            grade=req.grade,
            track=req.track,
            language=req.language,
        )


def _kind_of(body: dict[str, Any]) -> str:
    if "word" in body:
        return "words_from_word"
    if "sentence" in body:
        return "missing_word"
    if "letters" in body:
        return "anagram"
    return "missing_letter"


def _split_words(text: str) -> list[str]:
    for separator in (",", ";", "\n", "/", "|"):
        text = text.replace(separator, " ")
    return [part for part in text.split() if part]


def _length_range(kind: str, level: int) -> tuple[int, int]:
    if kind == "words_from_word":
        return 8, 12
    if kind == "missing_word":
        return 1, 100
    low = 3 + level // 3
    return low, low + 4


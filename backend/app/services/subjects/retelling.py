from typing import Any, ClassVar, Literal

from pydantic import BaseModel, Field

from app.config.settings import LLMSettings
from app.config.settings import settings as app_settings
from app.db.sql.models.enums import CheckMode
from app.db.sql.models.exercise import Exercise
from app.libs.embeddings.protocol import Embedder
from app.libs.language.sentences import build_splitter
from app.libs.llm.protocol import LLMClient
from app.services.errors import ServiceUnavailableError, ValidationError
from app.services.retelling.metrics import retelling_metrics
from app.services.retelling.store import EmbeddingStore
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

ATTEMPTS = 3
MIN_WORDS = 60
MAX_WORDS = 180
_ROUND = 3
_INSTRUCTION = {
    "ru": "Прочитай рассказ и перескажи его своими словами. Ответь голосовым сообщением.",
    "sl": "Preberi zgodbo in jo obnovi s svojimi besedami. Odgovori z glasovnim sporočilom.",
    "en": "Read the story and retell it in your own words. Answer with a voice message.",
}


class RetellBody(ExerciseBody):
    """A short text to read and retell."""

    translatable_fields: ClassVar[tuple[str, ...]] = ("title", "text")

    title: str = Field(default="", max_length=200)
    text: str = Field(min_length=20)


class RetellText(BaseModel):
    """What the LLM writes."""

    title: str = ""
    text: str


class RetellingModule:
    """Subject module for retelling; AI metrics help, the parent grades."""

    code: ClassVar[str] = "retelling"
    kinds: ClassVar[dict[str, type[ExerciseBody]]] = {"retell": RetellBody}
    answers: ClassVar[dict[str, type[ExerciseAnswer]]] = {}
    submission_kind: ClassVar[Literal["photo", "voice"]] = "voice"
    check_mode: ClassVar[CheckMode] = CheckMode.ASSISTED

    def __init__(
        self,
        llm: LLMClient | None = None,
        embedder: Embedder | None = None,
        store: EmbeddingStore | None = None,
        settings: LLMSettings | None = None,
        threshold: float | None = None,
    ) -> None:
        """
        Create the module.

        :param llm: client that writes the texts.
        :param embedder: embeds texts and transcripts.
        :param store: stored embeddings of source texts.
        :param settings: model names; the application settings by default.
        :param threshold: coverage below which a source sentence is missed;
            ``RETELL_SENTENCE_THRESHOLD`` by default.
        """
        self.llm = llm
        self.embedder = embedder
        self.store = store
        self.settings: LLMSettings = settings or app_settings
        self.threshold = (
            app_settings.retell_sentence_threshold if threshold is None else threshold
        )

    async def generate(self, req: GenerateRequest) -> ExerciseDraft:
        """
        Write a retelling text of 80 to 150 words for the level.

        :param req: generation request.
        :raises ValidationError: for an unsupported type or no text of fitting length.
        :raises ServiceUnavailableError: without an LLM client.
        :return: the draft; embeddings are computed after the exercise is stored.
        """
        if req.task_type_code not in self.kinds:
            raise ValidationError(f"unsupported retelling task type {req.task_type_code!r}")
        if self.llm is None:
            raise ServiceUnavailableError("retelling generation needs an LLM")
        target = min(150, 80 + req.level * 7)  # noqa: PLR2004
        for _ in range(ATTEMPTS):
            story = await self.llm.complete_json(
                model=self.settings.llm_model_generate,
                system=render_prompt(
                    "retelling_generate.md.j2",
                    grade=req.grade.value,
                    level=req.level,
                    language=req.language.value,
                    words=target,
                    min_words=MIN_WORDS,
                    max_words=MAX_WORDS,
                    note=req.note or req.hint,
                    examples=req.examples,
                ),
                user="Write the story.",
                schema=RetellText,
                purpose="retelling.text",
                family_id=req.family_id,
            )
            if MIN_WORDS <= len(story.text.split()) <= MAX_WORDS:
                return ExerciseDraft(
                    task_type_code="retell",
                    body=RetellBody(title=story.title.strip(), text=story.text.strip()).model_dump(mode="json"),
                    answer=None,
                    solution=None,
                    hints=[],
                    topic_code=req.topic_code,
                    level=req.level,
                    grade=req.grade,
                    track=req.track,
                    language=req.language,
                )
        raise ValidationError("no retelling text of a fitting length")

    def render(self, exercise: Exercise) -> TaskCard:
        """
        Build the neutral task view: the instruction and the text to read.

        :param exercise: exercise to show.
        :return: task card.
        """
        body = exercise.body
        instruction = _INSTRUCTION.get(exercise.language.value, _INSTRUCTION["en"])
        title = f"{body['title']}\n\n" if body.get("title") else ""
        return TaskCard(
            kind=self.code,
            text=f"{instruction}\n\n{title}{body['text']}",
            hint_available=bool(exercise.hints),
        )

    async def check(self, exercise: Exercise, sub: SubmissionInput) -> CheckResult:
        """
        Compare the transcript with the source text by meaning.

        The result is always for the parent: metrics only help to grade.

        :param exercise: exercise being solved.
        :param sub: submission with the transcript of the recording.
        :raises ServiceUnavailableError: without an embedder.
        :return: ``unreadable`` without a transcript, else ``needs_parent`` with
            similarity, per-sentence coverage, missed sentences and verbatim share.
        """
        transcript = (sub.transcript or "").strip()
        if not transcript:
            return CheckResult(result="unreadable")
        if self.embedder is None:
            raise ServiceUnavailableError("retelling check needs an embedder")
        language = exercise.language.value
        source_text = str(exercise.body["text"])
        sentences, source_full, source_vectors = await self._source(exercise, source_text)
        spoken = list(build_splitter(language).split(transcript)) or [transcript]
        vectors = await self.embedder.embed([transcript, *spoken])
        metrics = retelling_metrics(
            source_full,
            source_vectors,
            vectors[0],
            vectors[1:],
            source_text=source_text,
            transcript_text=transcript,
            threshold=self.threshold,
        )
        return CheckResult(
            result="needs_parent",
            confidence=None,
            extracted_answer=transcript,
            details={
                "similarity": round(metrics.similarity, _ROUND),
                "coverage": [round(value, _ROUND) for value in metrics.coverage],
                "missed_sentences": [sentences[index] for index in metrics.missed],
                "missed_indexes": metrics.missed,
                "verbatim_ratio": round(metrics.verbatim_ratio, _ROUND),
                "threshold": self.threshold,
                "model": self.embedder.model,
            },
        )

    async def _source(
        self, exercise: Exercise, text: str
    ) -> tuple[list[str], list[float], list[list[float]]]:
        assert self.embedder is not None
        stored = await self.store.load(exercise.id) if self.store else None
        if (
            stored is not None
            and stored.model == self.embedder.model
            and stored.dim == self.embedder.dim
            and stored.sentences
        ):
            return (
                [item for item, _ in stored.sentences],
                stored.full,
                [vector for _, vector in stored.sentences],
            )
        sentences = list(build_splitter(exercise.language.value).split(text)) or [text]
        vectors: list[Any] = await self.embedder.embed([text, *sentences])
        return sentences, vectors[0], vectors[1:]

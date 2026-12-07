import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from app.db.sql.models.enums import ExerciseOrigin, Grade, Language, Track
from app.db.sql.models.exercise import Exercise
from app.services.errors import ServiceUnavailableError, ValidationError
from app.services.subjects.base import GenerateRequest, SubmissionInput
from app.services.subjects.retelling import RetellBody, RetellingModule, RetellText
from tests.fakes import FakeLLM

SOURCE = "Кот спал дома. Пёс бежал в лес. Потом они пошли в дом."
KEYWORDS = ("кот", "пёс", "дом", "лес")


class _BagEmbedder:
    """Embeds a text as the counts of a few keywords."""

    model = "bag"
    dim = len(KEYWORDS)

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return [[float(text.lower().count(word)) for word in KEYWORDS] for text in texts]


def _exercise(text: str = SOURCE, title: str = "Друзья") -> Exercise:
    return Exercise(
        **{
            "id": uuid.uuid4(),
            "subject_id": 1,
            "task_type_id": 1,
            "grade": Grade.G2,
            "language": Language.RU,
            "origin": ExerciseOrigin.BOOK,
            "level": 3,
            "body": {"title": title, "text": text},
            "hints": [],
            "created_at": datetime.now(UTC),
        }
    )


def _sub(transcript: str | None) -> SubmissionInput:
    return SubmissionInput(
        assignment_id=uuid.uuid4(), exercise_id=uuid.uuid4(), transcript=transcript
    )


def _request(level: int = 5) -> GenerateRequest:
    return GenerateRequest(
        task_type_code="retell",
        grade=Grade.G2,
        track=Track.REGULAR,
        level=level,
        language=Language.RU,
    )


def test_class_vars_match_the_spec() -> None:
    """Retelling is handed in by voice and checked with assistance."""
    assert RetellingModule.submission_kind == "voice"
    assert RetellingModule.check_mode.value == "assisted"
    assert set(RetellingModule.kinds) == {"retell"}


def test_render_shows_instruction_title_and_text() -> None:
    """The card has the instruction, the title and the text to read."""
    card = RetellingModule().render(_exercise())
    assert card.text.startswith("Прочитай рассказ")
    assert "Друзья" in card.text
    assert card.text.endswith(SOURCE)


async def test_check_reports_similarity_and_missed_sentences() -> None:
    """The retelling lacks the dog and the forest; the parent sees which."""
    embedder = _BagEmbedder()
    module = RetellingModule(embedder=embedder, threshold=0.6)  # type: ignore[arg-type]
    result = await module.check(_exercise(), _sub("Кот спал дома. Они пошли в дом."))
    assert result.result == "needs_parent"
    assert result.confidence is None
    assert result.extracted_answer == "Кот спал дома. Они пошли в дом."
    details = result.details
    assert details["similarity"] == pytest.approx(0.845, abs=0.001)
    assert details["coverage"] == [1.0, 0.0, 1.0]
    assert details["missed_sentences"] == ["Пёс бежал в лес."]
    assert details["missed_indexes"] == [1]
    assert details["verbatim_ratio"] == pytest.approx(0.6)
    assert details["model"] == "bag"
    assert embedder.calls[0] == [SOURCE, *SOURCE_SENTENCES]


SOURCE_SENTENCES = ["Кот спал дома.", "Пёс бежал в лес.", "Потом они пошли в дом."]


async def test_check_without_transcript_is_unreadable() -> None:
    """No transcript is not an attempt."""
    module = RetellingModule(embedder=_BagEmbedder())  # type: ignore[arg-type]
    for transcript in (None, "", "  "):
        assert (await module.check(_exercise(), _sub(transcript))).result == "unreadable"


async def test_check_needs_an_embedder() -> None:
    """Without an embedder the check cannot run."""
    with pytest.raises(ServiceUnavailableError):
        await RetellingModule().check(_exercise(), _sub("Кот спал."))


async def test_generate_accepts_a_text_of_fitting_length() -> None:
    """A story of 60-180 words becomes a draft with title and text."""
    story = " ".join(["слово"] * 90) + "."
    llm = FakeLLM()
    llm.queue("retelling.text", RetellText(title=" Лето ", text=story))
    draft = await RetellingModule(llm=llm).generate(_request())
    body = RetellBody.model_validate(draft.body)
    assert body.title == "Лето"
    assert body.text == story
    assert draft.answer is None
    assert draft.task_type_code == "retell"
    assert "about 115 words" in llm.calls[0]["system"]


async def test_generate_retries_short_texts_then_gives_up() -> None:
    """Too short stories are retried three times, then refused."""
    llm = FakeLLM()
    llm.queue("retelling.text", *[RetellText(title="x", text="Слишком коротко.")] * 3)
    with pytest.raises(ValidationError, match="fitting length"):
        await RetellingModule(llm=llm).generate(_request())
    assert len(llm.calls) == 3
    with pytest.raises(ServiceUnavailableError):
        await RetellingModule().generate(_request())
    with pytest.raises(ValidationError, match="unsupported"):
        await RetellingModule(llm=llm).generate(
            _request().model_copy(update={"task_type_code": "nope"})
        )

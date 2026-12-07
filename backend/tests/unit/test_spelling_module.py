import uuid

import pytest

from app.db.sql.models.enums import ExerciseOrigin, Grade, Language, Track
from app.db.sql.models.exercise import Exercise
from app.services.errors import ServiceUnavailableError, ValidationError
from app.services.subjects.base import ExtractedAnswer, GenerateRequest, SubmissionInput
from app.services.subjects.spelling import (
    AnagramBody,
    MissingLetterBody,
    MissingWordBody,
    SpellingModule,
    SpellingProposal,
    WordsFromWordBody,
)
from tests.fakes import FakeLexicon, FakeLexiconRegistry, FakeLLM

WORDS = ["репа", "пепел", "перепел", "перепелка", "елка", "лето", "молоко", "кот", "мост"]


def _module(llm: FakeLLM | None = None, **kwargs: object) -> SpellingModule:
    lexicon = FakeLexicon("ru", WORDS)
    return SpellingModule(llm, FakeLexiconRegistry(lexicon), **kwargs)  # type: ignore[arg-type]


def _exercise(body: dict, answer: dict, language: Language = Language.RU) -> Exercise:
    return Exercise(
        **{
            "id": uuid.uuid4(),
            "subject_id": 1,
            "task_type_id": 1,
            "grade": Grade.G2,
            "language": language,
            "origin": ExerciseOrigin.BOOK,
            "level": 3,
            "body": body,
            "answer": answer,
            "hints": [],
        }
    )


def _sub(text: str | None, readable: bool = True, confidence: float = 0.9) -> SubmissionInput:
    return SubmissionInput(
        assignment_id=uuid.uuid4(),
        exercise_id=uuid.uuid4(),
        extracted=ExtractedAnswer(
            readable=readable, extracted_answer=text, confidence=confidence
        ),
    )


def test_render_uses_the_language_of_the_exercise() -> None:
    """Instructions follow the exercise language; anagram letters are spaced."""
    module = _module()
    ru = module.render(_exercise({"text": "м_локо"}, {"word": "молоко", "letters": ["о"]}))
    assert ru.text == "Вставь пропущенную букву:\nм_локо"
    sl = module.render(
        _exercise({"text": "m_leko"}, {"word": "mleko", "letters": ["i"]}, Language.SL)
    )
    assert sl.text.startswith("Vstavi manjkajočo črko:")
    anagram = module.render(_exercise({"letters": "тоск"}, {"words": ["кост"]}))
    assert anagram.text.endswith("Т О С К")
    words = module.render(
        _exercise({"word": "перепелка", "min_length": 3}, {"valid_words": []})
    )
    assert "перепелка" in words.text
    assert "3" in words.text


@pytest.mark.parametrize(
    ("answer", "expected"),
    [("о", "correct"), ("молоко", "correct"), ("а", "incorrect"), ("Молоко.", "correct")],
)
async def test_missing_letter_accepts_letter_or_word(answer: str, expected: str) -> None:
    """Both the letter and the whole word count; anything else does not."""
    exercise = _exercise({"text": "м_локо"}, {"word": "молоко", "letters": ["о"]})
    result = await _module().check(exercise, _sub(answer))
    assert result.result == expected


async def test_missing_word_and_anagram_compare_normalized_words() -> None:
    """ё/е are the same by default and different in strict mode."""
    sentence = _exercise({"sentence": "Мы ели ___."}, {"words": ["ёжика"]})
    assert (await _module().check(sentence, _sub("Ежика"))).result == "correct"
    assert (await _module(yo_strict=True).check(sentence, _sub("ежика"))).result == "incorrect"
    anagram = _exercise({"letters": "тоск"}, {"words": ["кост", "скот"]})
    assert (await _module().check(anagram, _sub("скот"))).result == "correct"
    assert (await _module().check(anagram, _sub("стол"))).result == "incorrect"


async def test_unreadable_answers_are_reported() -> None:
    """No answer or an unreadable one is not an attempt."""
    exercise = _exercise({"sentence": "Мы ___."}, {"words": ["ели"]})
    for sub in (_sub(None), _sub("ели", readable=False)):
        assert (await _module().check(exercise, sub)).result == "unreadable"
    empty = SubmissionInput(assignment_id=uuid.uuid4(), exercise_id=uuid.uuid4())
    assert (await _module().check(exercise, empty)).result == "unreadable"


async def test_words_from_word_counts_valid_words() -> None:
    """Letters, length and dictionary form decide; the count is in the details."""
    exercise = _exercise(
        {"word": "перепелка", "min_length": 3},
        {"valid_words": ["репа", "пепел", "перепел"], "min_words": 3},
    )
    good = await _module().check(exercise, _sub("репа, пепел, перепел"))
    assert good.result == "correct"
    assert good.details["valid_count"] == 3
    mixed = await _module().check(exercise, _sub("репа пе пепелл перепелка лето"))
    assert mixed.result == "incorrect"
    assert mixed.details["valid"] == ["репа"]
    assert set(mixed.details["invalid"]) == {"пе", "пепелл", "перепелка", "лето"}


async def test_words_from_word_uses_the_lexicon_beyond_the_precomputed_list() -> None:
    """A word missing from the precomputed list still counts if the lexicon knows it."""
    exercise = _exercise(
        {"word": "перепелка", "min_length": 3}, {"valid_words": [], "min_words": 1}
    )
    result = await _module().check(exercise, _sub("репа"))
    assert result.result == "correct"


async def test_generate_missing_letter_makes_a_gap() -> None:
    """The LLM gives a known word; code hides a vowel and keeps the answer."""
    llm = FakeLLM()
    llm.queue("spelling.missing_letter", SpellingProposal(word="молоко"))
    draft = await _module(llm).generate(_request("missing_letter", seed=1))
    body = MissingLetterBody.model_validate(draft.body)
    assert body.text.count("_") == 1
    assert draft.answer is not None
    word = draft.answer["word"]
    assert word == "молоко"
    gap = body.text.index("_")
    assert draft.answer["letters"] == [word[gap]]
    assert body.text.replace("_", word[gap]) == word


async def test_generate_retries_unknown_words_then_gives_up() -> None:
    """Words the lexicon does not know are rejected; no valid proposal is an error."""
    llm = FakeLLM()
    llm.queue("spelling.anagram", *[SpellingProposal(word="абракадабра")] * 4)
    with pytest.raises(ValidationError, match="no valid"):
        await _module(llm).generate(_request("anagram"))
    llm.queue(
        "spelling.anagram", SpellingProposal(word="абракадабра"), SpellingProposal(word="мост")
    )
    draft = await _module(llm).generate(_request("anagram", seed=3))
    assert sorted(AnagramBody.model_validate(draft.body).letters) == sorted("мост")
    assert AnagramBody.model_validate(draft.body).letters != "мост"
    assert draft.answer == {"words": ["мост"]}


async def test_generate_missing_word_needs_one_gap_and_a_known_word() -> None:
    """The sentence must hold exactly one gap and the removed word must be known."""
    llm = FakeLLM()
    llm.queue(
        "spelling.missing_word",
        SpellingProposal(sentence="Кот ___ ___.", missing_word="лето"),
        SpellingProposal(sentence="Мы любим ___.", missing_word="zzz"),
        SpellingProposal(sentence="Мы любим ___.", missing_word="лето"),
    )
    draft = await _module(llm).generate(_request("missing_word"))
    assert MissingWordBody.model_validate(draft.body).sentence == "Мы любим ___."
    assert draft.answer == {"words": ["лето"]}
    assert draft.solution == "Мы любим лето."


async def test_generate_words_from_word_lists_permitted_words() -> None:
    """Permitted words come from the lexicon and set the threshold."""
    llm = FakeLLM()
    llm.queue("spelling.words_from_word", SpellingProposal(word="перепелка"))
    draft = await _module(llm).generate(_request("words_from_word", level=4))
    body = WordsFromWordBody.model_validate(draft.body)
    assert body.word == "перепелка"
    assert draft.answer is not None
    assert draft.answer["valid_words"] == ["елка", "пепел", "перепел", "репа"]
    assert draft.answer["min_words"] == 4


async def test_generate_needs_collaborators_and_a_supported_type() -> None:
    """Without LLM or lexicon, or for an unknown type, generation refuses."""
    with pytest.raises(ServiceUnavailableError):
        await SpellingModule().generate(_request("anagram"))
    with pytest.raises(ValidationError, match="unsupported"):
        await _module(FakeLLM()).generate(_request("nope"))


def _request(kind: str, level: int = 3, seed: int | None = None) -> GenerateRequest:
    return GenerateRequest(
        task_type_code=kind,
        grade=Grade.G2,
        track=Track.REGULAR,
        level=level,
        language=Language.RU,
        seed=seed,
    )


def test_render_reads_a_words_from_word_body_without_min_length() -> None:
    """A body saved without the default min_length is still a words_from_word task."""
    card = _module().render(_exercise({"word": "перепелка"}, {"valid_words": []}))
    assert "перепелка" in card.text


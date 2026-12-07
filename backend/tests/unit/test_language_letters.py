import pytest

from app.libs.language.letters import can_build, letter_counts, normalize_word
from app.libs.language.sentences import RegexSplitter


@pytest.mark.parametrize(
    ("raw", "strict", "expected"),
    [
        (" Ёлка. ", False, "елка"),
        ("Ёлка", True, "ёлка"),
        ("«Дом»,", False, "дом"),
        ("MLEKO!", False, "mleko"),
    ],
)
def test_normalize_word(raw: str, strict: bool, expected: str) -> None:
    """Words are lowercased, stripped of punctuation and, by default, ё is е."""
    assert normalize_word(raw, yo_strict=strict) == expected


def test_can_build_respects_letter_counts() -> None:
    """A word can use each letter at most as often as the source has it."""
    assert can_build("перепелка", "перец") is False
    assert can_build("перепелка", "пепел") is True
    assert can_build("перепелка", "пелена") is False
    assert can_build("мама", "мама") is True
    assert can_build("мама", "мамаа") is False


def test_letter_counts_ignores_non_letters() -> None:
    """Spaces and digits are not counted."""
    assert letter_counts("а б-а1") == {"а": 2, "б": 1}


def test_regex_splitter_splits_at_sentence_ends() -> None:
    """Sentence ends followed by a capital letter split the text."""
    text = "Мама мыла раму. Папа читал газету! А потом все пили чай? Да."
    assert RegexSplitter().split(text) == [
        "Мама мыла раму.",
        "Папа читал газету!",
        "А потом все пили чай?",
        "Да.",
    ]


def test_regex_splitter_keeps_abbreviation_like_lowercase() -> None:
    """A full stop before a lowercase letter does not end the sentence."""
    assert RegexSplitter().split("Это т. е. один пример.") == ["Это т. е. один пример."]

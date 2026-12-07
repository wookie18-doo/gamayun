# ruff: noqa: RUF001, RUF002  # Cyrillic text and unicode minus are intentional
from fractions import Fraction

import pytest

from app.services.subjects.math_check import (
    logic_matches,
    normalize_item,
    normalize_number,
    normalize_set,
    normalize_text,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("12", Fraction(12)),
        ("  7 ", Fraction(7)),
        ("1 000", Fraction(1000)),
        ("1 000", Fraction(1000)),
        ("12 345 678", Fraction(12345678)),
        ("3,5", Fraction(7, 2)),
        ("3.5", Fraction(7, 2)),
        ("0,25", Fraction(1, 4)),
        ("1 000,5", Fraction(2001, 2)),
        ("1,000", Fraction(1)),
        ("−7", Fraction(-7)),
        ("- 7", Fraction(-7)),
        ("3/4", Fraction(3, 4)),
        ("3 / 4", Fraction(3, 4)),
        ("−3/4", Fraction(-3, 4)),
        ("1 1/2", Fraction(3, 2)),
        ("−1 1/2", Fraction(-3, 2)),
        ("50%", Fraction(50)),
        ("50 %", Fraction(50)),
        ("12 см", Fraction(12)),
        ("12 cm2", Fraction(12)),
        ("7 яблок", Fraction(7)),
        ("12.", Fraction(12)),
        ("12 см.", Fraction(12)),
        ("= 42", Fraction(42)),
        ("6/3", Fraction(2)),
    ],
)
def test_normalize_number_accepts(raw: str, expected: Fraction) -> None:
    """Numbers written in the supported ways give exact values."""
    assert normalize_number(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["", "abc", "2/0", "1 1/0", "12 34", "1 00", "12 3 apples", "--5", "три", "."],
)
def test_normalize_number_rejects(raw: str) -> None:
    """Text that is not a single number gives None."""
    assert normalize_number(raw) is None


def test_equivalent_spellings_are_equal() -> None:
    """Different spellings of one value compare equal."""
    values = {normalize_number(x) for x in ["0,5", "0.5", "1/2", "2/4"]}
    assert normalize_number("0,5") == normalize_number("1/2")
    assert normalize_number("1 1/2") == normalize_number("1,5")
    assert len(values - {None}) == 1


def test_normalize_text_folds_case_yo_and_punctuation() -> None:
    """Text answers ignore case, ё/е, punctuation and spacing."""
    assert normalize_text("  Ёж! ") == normalize_text("еж")
    assert normalize_text("Аня,  Боря.") == "аня боря"
    assert normalize_text("«Да»") == "да"


def test_normalize_item_prefers_numbers() -> None:
    """An item is a number if it looks like one, else normalized text."""
    assert normalize_item("3,5") == Fraction(7, 2)
    assert normalize_item("Ёж.") == "еж"


@pytest.mark.parametrize(
    "raw",
    [
        "1;2;3",
        "3; 1; 2",
        "1\n2\n3",
        "1\r\n2\r\n3",
        "1; 2; 2; 3",
        "1\n2; 3",
        "1\u20282\u20293",
    ],
)
def test_normalize_set_ignores_order_and_splits_on_semicolons_and_new_lines(
    raw: str,
) -> None:
    """Only semicolons and line breaks separate answers; order is ignored."""
    assert normalize_set(raw) == frozenset({Fraction(1), Fraction(2), Fraction(3)})


@pytest.mark.parametrize("raw", ["1, 2, 3", "1,2,3", "3 2 1", "1, 2"])
def test_commas_and_spaces_never_separate_answers(raw: str) -> None:
    """Without a semicolon or a line break the text is a single item."""
    assert len(normalize_set(raw)) == 1


def test_normalize_set_keeps_decimal_comma() -> None:
    """A comma inside an item is a decimal separator, not a splitter."""
    assert normalize_set("3,5") == frozenset({Fraction(7, 2)})
    assert normalize_set("3,5; 2") == frozenset({Fraction(7, 2), Fraction(2)})
    assert normalize_set("1/2; 0,5") == frozenset({Fraction(1, 2)})


def test_normalize_set_does_not_split_thousands() -> None:
    """A space-grouped number stays one item."""
    assert normalize_set("1 000") == frozenset({Fraction(1000)})


def test_normalize_set_of_words() -> None:
    """Word items are compared case-insensitively."""
    assert normalize_set("Аня; Боря") == normalize_set("боря; аня.")
    assert normalize_set("Аня; Боря") != normalize_set("Аня; Вера")
    assert len(normalize_set("Аня, Боря")) == 1


def test_logic_matches_compares_a_set_of_items_in_any_order() -> None:
    """Every listed item is required, separated by semicolons or new lines."""
    answer = {"items": ["Аня", "Боря"]}

    assert logic_matches(answer, "боря; аня")
    assert logic_matches(answer, "Аня\nБоря")
    assert not logic_matches(answer, "Аня")
    assert not logic_matches(answer, "Аня; Боря; Вера")


def test_logic_matches_compares_a_number_answer_as_a_number() -> None:
    """A numeric text answer matches the number however it is written."""
    assert logic_matches({"text": "12"}, "12,0")
    assert logic_matches({"text": "7/2"}, "3,5")
    assert not logic_matches({"text": "12"}, "13")


def test_logic_matches_compares_a_text_answer_normalized() -> None:
    """A word answer ignores case, punctuation and the letter ё."""
    assert logic_matches({"text": "Ёж"}, "еж.")
    assert not logic_matches({"text": "Ёж"}, "ёжик")

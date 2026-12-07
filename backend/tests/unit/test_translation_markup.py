# ruff: noqa: RUF001
import pytest

from app.services.content.translation_markup import protect, unprotect

_CASES = [
    ("У Пети 12 яблок", "У Пети <x>12</x> яблок"),
    ("Сколько будет 3/4 + 1/2?", "Сколько будет <x>3/4 + 1/2</x>?"),
    ("Длина 3,5 кг", "Длина <x>3,5</x> кг"),
    ("Было 2.75 литра.", "Было <x>2.75</x> литра."),
    ("Реши $x^2+1$ сейчас", "Реши <x>$x^2+1$</x> сейчас"),
    ("Вычисли (12 - 5) × 3 = 21", "Вычисли <x>(12 - 5) × 3 = 21</x>"),
    ("На 5 + 3 яблока", "На <x>5 + 3</x> яблока"),
    ("Температура -5 градусов", "Температура <x>-5</x> градусов"),
    ("Найди x + 3 = 8", "Найди <x>x + 3 = 8</x>"),
    ("Скидка 20% на товар", "Скидка <x>20%</x> на товар"),
    ("1 < 2", "<x>1 &lt; 2</x>"),
    ("Tom & Jerry", "Tom &amp; Jerry"),
    ("Сколько их?", "Сколько их?"),
]


@pytest.mark.parametrize(("raw", "protected"), _CASES)
def test_protect_wraps_numbers_and_formulas(raw: str, protected: str) -> None:
    """Numbers, expressions and formulas go into tags; the rest is escaped."""
    assert protect(raw) == protected


@pytest.mark.parametrize(("raw", "protected"), _CASES)
def test_round_trip(raw: str, protected: str) -> None:
    """Stripping the tags gives the original text back."""
    assert unprotect(protect(raw)) == raw


def test_hyphenated_words_are_not_formulas() -> None:
    """A dash between Latin words is not an operator."""
    assert protect("a well-known fact") == "a well-known fact"


def test_display_formula_is_kept_whole() -> None:
    """A $$...$$ block, even over several lines, is one protected span."""
    raw = "Дано:\n$$a < b\n+ 1$$\nДокажи."
    assert protect(raw) == "Дано:\n<x>$$a &lt; b\n+ 1$$</x>\nДокажи."
    assert unprotect(protect(raw)) == raw


def test_literal_ampersand_and_angle_survive_the_round_trip() -> None:
    """Raw & and < are escaped for the translator and restored afterwards."""
    raw = "Tom & Jerry say a < b and c > d"
    assert "&amp;" in protect(raw)
    assert "&lt;" in protect(raw)
    assert unprotect(protect(raw)) == raw


def test_unprotect_decodes_quote_and_numeric_entities() -> None:
    """Entities a translator may emit are decoded."""
    text = "&quot;a&quot; &apos;b&apos; &#65;&#x42; &amp;lt;"
    assert unprotect(text) == "\"a\" 'b' AB &lt;"


def test_unprotect_handles_translated_text_and_literal_entities() -> None:
    """Tags are stripped from translator output and entities decoded once."""
    assert unprotect("Koliko je <x>3/4</x> kg?") == "Koliko je 3/4 kg?"
    assert unprotect(protect("&lt; and <x>")) == "&lt; and <x>"

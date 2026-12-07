import re

import pytest

from app.libs.language.translit import (
    USERNAME_BASE_MAX,
    slugify,
    slugify_username,
)


@pytest.mark.parametrize(
    ("first", "last", "expected"),
    [
        ("Иван", "Петров", "ivan_petrov"),
        ("Анна", "Кох", "anna_kokh"),  # noqa: RUF001
        ("Žiga", "Šuštar", "ziga_sustar"),
        ("Črt", "Žagar", "crt_zagar"),
        ("John", "Smith", "john_smith"),
    ],
)
def test_slugify_username(first: str, last: str, expected: str) -> None:
    """Cyrillic and diacritics become a lowercase ascii ``first_last``."""
    assert slugify_username(first, last) == expected


@pytest.mark.parametrize(
    ("first", "last"),
    [("Анна-Мария", "О'Брайен"), ("Jean Luc", "Ünal"), ("  Ёж ", "Ъ")],  # noqa: RUF001
)
def test_slugify_username_charset(first: str, last: str) -> None:
    """Whatever the input, the result only has ``[a-z0-9_]``."""
    assert re.fullmatch(r"[a-z0-9_]+", slugify_username(first, last))


def test_slugify_username_falls_back_when_nothing_remains() -> None:
    """Names without any transliterable letters give a placeholder."""
    assert slugify_username("!!!", "???") == "user"


def test_slugify_username_skips_empty_part() -> None:
    """An empty last name doesn't leave a trailing underscore."""
    assert slugify_username("Иван", "") == "ivan"


def test_slugify_is_empty_for_symbols_only() -> None:
    """Text with no letters or digits slugifies to an empty string."""
    assert slugify("!?") == ""


def test_slugify_username_cyrillic_shape() -> None:
    """Less common letters still give a plain ascii ``first_last`` shape."""
    result = slugify_username("Юлия", "Щукина")
    assert re.fullmatch(r"[a-z0-9_]+", result)
    assert result.startswith("yul")
    assert "_" in result
    olga = slugify_username("Ольга", "Ильина")
    assert re.fullmatch(r"[a-z0-9_]+", olga)
    assert olga.startswith("olga_")


def test_slugify_username_is_bounded() -> None:
    """Long names are truncated so a numeric suffix still fits 150 chars."""
    result = slugify_username("Щ" * 150, "Щ" * 150)
    assert 0 < len(result) <= USERNAME_BASE_MAX

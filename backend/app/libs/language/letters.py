from collections import Counter

_YO = str.maketrans({"ё": "е", "Ё": "Е"})
_TRAILING = " \t\n.,;:!?\"'«»()[]-–—"


def normalize_word(word: str, *, yo_strict: bool = False) -> str:
    """
    Bring a written word to a comparable form.

    :param word: word as written.
    :param yo_strict: keep ё distinct from е when True.
    :return: lowercase word without surrounding punctuation.
    """
    cleaned = word.strip(_TRAILING).lower()
    return cleaned if yo_strict else cleaned.translate(_YO)


def letter_counts(word: str) -> Counter[str]:
    """
    Count the letters of a word.

    :param word: lowercase word.
    :return: occurrences per letter, non-letters ignored.
    """
    return Counter(char for char in word if char.isalpha())


def can_build(source: str, candidate: str) -> bool:
    """
    Tell whether a word can be made from the letters of another word.

    :param source: the word that supplies letters.
    :param candidate: the word to build.
    :return: True if no letter is used more often than the source has it.
    """
    available = letter_counts(source)
    needed = letter_counts(candidate)
    return all(available[char] >= count for char, count in needed.items())

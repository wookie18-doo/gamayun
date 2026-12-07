from collections.abc import Sequence
from typing import Protocol


class Lexicon(Protocol):
    """A dictionary of one language: word forms, lemmas and word search."""

    language: str

    async def is_word(self, form: str) -> bool:
        """
        Tell whether a string is a known word form.

        :param form: lowercase word.
        :return: True if the dictionary knows it.
        """
        ...

    async def lemmas(self, form: str) -> set[str]:
        """
        Find the lemmas a word form can come from.

        :param form: lowercase word.
        :return: lemmas; empty if the form is unknown.
        """
        ...

    async def is_initial_form(self, word: str) -> bool:
        """
        Tell whether a word is a known word in its initial (dictionary) form.

        :param word: lowercase word.
        :return: True if the word is its own lemma.
        """
        ...

    async def words_from_letters(self, letters: str, min_length: int) -> set[str]:
        """
        Find the initial-form words that can be made from some letters.

        Each letter is used at most as many times as it occurs. Returns an
        empty set when the dictionary cannot enumerate words.

        :param letters: the available letters.
        :param min_length: shortest word to return.
        :return: matching words.
        """
        ...


class SentenceSplitter(Protocol):
    """Splits a text into sentences."""

    def split(self, text: str) -> Sequence[str]:
        """
        Split a text.

        :param text: text to split.
        :return: sentences in order, without empty ones.
        """
        ...

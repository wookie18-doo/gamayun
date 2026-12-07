from collections.abc import Sequence
from functools import lru_cache

from razdel import sentenize


@lru_cache(maxsize=1)
def _analyzer():  # noqa: ANN202
    import pymorphy3

    return pymorphy3.MorphAnalyzer()


class Pymorphy3Lexicon:
    """Russian lexicon on pymorphy3; it cannot enumerate words."""

    language = "ru"

    async def is_word(self, form: str) -> bool:
        """
        Tell whether pymorphy3 knows the word.

        :param form: lowercase word.
        :return: True if some analysis is a dictionary one.
        """
        return any(item.is_known for item in _analyzer().parse(form))

    async def lemmas(self, form: str) -> set[str]:
        """
        Find the lemmas of a known word form.

        :param form: lowercase word.
        :return: lemmas; empty for unknown words.
        """
        return {item.normal_form for item in _analyzer().parse(form) if item.is_known}

    async def is_initial_form(self, word: str) -> bool:
        """
        Tell whether the word is a known word equal to one of its lemmas.

        :param word: lowercase word.
        :return: True for a dictionary form.
        """
        return word in await self.lemmas(word)

    async def words_from_letters(self, letters: str, min_length: int) -> set[str]:
        """
        Not supported: pymorphy3 cannot list words.

        :param letters: the available letters.
        :param min_length: shortest word.
        :return: always empty.
        """
        return set()


class RazdelSplitter:
    """Russian sentence splitter on razdel."""

    def split(self, text: str) -> Sequence[str]:
        """
        Split a Russian text into sentences.

        :param text: text to split.
        :return: sentences in order.
        """
        return [item.text.strip() for item in sentenize(text) if item.text.strip()]

from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.lexicon_query import LexiconQuery
from app.db.sql.models.enums import Language
from app.libs.language.letters import letter_counts
from app.libs.language.protocol import Lexicon
from app.libs.language.ru import Pymorphy3Lexicon


class DbLexicon:
    """A lexicon read from the ``lexicon_form`` table, one short session a call."""

    def __init__(
        self, language: Language, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        self.language = language.value
        self._language = language
        self._factory = session_factory

    async def is_word(self, form: str) -> bool:
        """
        Tell whether the form is in the table.

        :param form: lowercase word.
        :return: True if known.
        """
        async with self._factory() as session:
            return await LexiconQuery(session).has_form(self._language, form)

    async def lemmas(self, form: str) -> set[str]:
        """
        Find the lemmas of a form.

        :param form: lowercase word.
        :return: lemmas; empty if unknown.
        """
        async with self._factory() as session:
            return await LexiconQuery(session).lemmas_of(self._language, form)

    async def is_initial_form(self, word: str) -> bool:
        """
        Tell whether the word is a known lemma of itself.

        :param word: lowercase word.
        :return: True for a dictionary form.
        """
        return word in await self.lemmas(word)

    async def words_from_letters(self, letters: str, min_length: int) -> set[str]:
        """
        Find the lemmas that can be built from some letters.

        :param letters: the available letters.
        :param min_length: shortest word.
        :return: matching lemmas, each letter used at most as often as given.
        """
        available = letter_counts(letters)
        async with self._factory() as session:
            candidates = await LexiconQuery(session).lemma_candidates(
                self._language, letters, min_length, sum(available.values())
            )
        return {
            word
            for word in candidates
            if all(available[char] >= count for char, count in letter_counts(word).items())
        }


class CombinedLexicon:
    """Checks with one lexicon and enumerates with another."""

    def __init__(self, checker: Lexicon, enumerator: Lexicon) -> None:
        self.language = checker.language
        self._checker = checker
        self._enumerator = enumerator

    async def is_word(self, form: str) -> bool:
        """
        Ask the checker.

        :param form: lowercase word.
        :return: True if known.
        """
        return await self._checker.is_word(form)

    async def lemmas(self, form: str) -> set[str]:
        """
        Ask the checker.

        :param form: lowercase word.
        :return: lemmas.
        """
        return await self._checker.lemmas(form)

    async def is_initial_form(self, word: str) -> bool:
        """
        Ask the checker.

        :param word: lowercase word.
        :return: True for a dictionary form.
        """
        return await self._checker.is_initial_form(word)

    async def words_from_letters(self, letters: str, min_length: int) -> set[str]:
        """
        Ask the enumerator and keep what the checker accepts.

        :param letters: the available letters.
        :param min_length: shortest word.
        :return: matching words.
        """
        found = await self._enumerator.words_from_letters(letters, min_length)
        return {word for word in found if await self._checker.is_initial_form(word)}


class LexiconRegistry:
    """Lexicons by language: Russian on pymorphy3, the rest from the database."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = session_factory

    def get(self, language: Language) -> Lexicon:
        """
        Pick the lexicon of a language.

        :param language: content language.
        :return: lexicon; Russian checks with pymorphy3 and lists from the table.
        """
        database = DbLexicon(language, self._factory)
        if language == Language.RU:
            return CombinedLexicon(Pymorphy3Lexicon(), database)
        return database

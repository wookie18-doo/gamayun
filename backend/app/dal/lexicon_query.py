from collections.abc import Sequence

from sqlalchemy import delete, func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.sql.base_query import BaseQuery
from app.db.sql.models.enums import Language
from app.db.sql.models.lexicon import LexiconForm

_BATCH = 5000


class LexiconQuery(BaseQuery[LexiconForm]):
    """Word forms and lemmas of the dictionaries loaded into the database."""

    _model = LexiconForm

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def has_form(self, language: Language, form: str) -> bool:
        """
        Tell whether a word form is in the dictionary.

        :param language: dictionary language.
        :param form: lowercase word form.
        :return: True if the form is known.
        """
        result = await self.session.exec(
            select(LexiconForm.id)
            .where(LexiconForm.language == language, LexiconForm.form == form)
            .limit(1)
        )
        return result.first() is not None

    async def lemmas_of(self, language: Language, form: str) -> set[str]:
        """
        Find the lemmas of a word form.

        :param language: dictionary language.
        :param form: lowercase word form.
        :return: lemmas; empty if the form is unknown.
        """
        result = await self.session.exec(
            select(LexiconForm.lemma).where(
                LexiconForm.language == language, LexiconForm.form == form
            )
        )
        return set(result.all())

    async def lemma_candidates(
        self, language: Language, alphabet: str, min_length: int, max_length: int
    ) -> set[str]:
        """
        Find lemmas written only with some letters and of a limited length.

        The caller still has to check how often each letter is used.

        :param language: dictionary language.
        :param alphabet: letters the lemma may contain.
        :param min_length: shortest lemma.
        :param max_length: longest lemma.
        :return: lemmas that are their own form.
        """
        letters = "".join(sorted({char for char in alphabet if char.isalpha()}))
        pattern = f"^[{letters}]+$"
        result = await self.session.exec(
            select(LexiconForm.lemma)
            .where(
                LexiconForm.language == language,
                col(LexiconForm.form) == col(LexiconForm.lemma),
                func.length(col(LexiconForm.lemma)).between(min_length, max_length),
                col(LexiconForm.lemma).op("~")(pattern),
            )
            .distinct()
        )
        return set(result.all())

    async def count(self, language: Language) -> int:
        """
        Count the entries of a language.

        :param language: dictionary language.
        :return: number of rows.
        """
        result = await self.session.exec(
            select(func.count())
            .select_from(LexiconForm)
            .where(LexiconForm.language == language)
        )
        return int(result.one())

    async def replace(
        self, language: Language, rows: Sequence[tuple[str, str, str | None]]
    ) -> int:
        """
        Replace the dictionary of a language.

        :param language: dictionary language.
        :param rows: ``(form, lemma, pos)`` triples.
        :return: number of rows stored.
        """
        await self.session.exec(  # type: ignore[call-overload]
            delete(LexiconForm).where(col(LexiconForm.language) == language)
        )
        for start in range(0, len(rows), _BATCH):
            for form, lemma, pos in rows[start : start + _BATCH]:
                self.session.add(
                    LexiconForm(language=language, form=form, lemma=lemma, pos=pos)
                )
            await self.session.flush()
        return len(rows)

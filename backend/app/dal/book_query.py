"""
Router in front of the concrete book DAOs.

``BookQuery`` inherits from ``app.dal.sql.book_dao.BookDAO`` and adds the
visibility rule and the domain-level operations the content services need.
"""

import uuid
from datetime import timedelta

from sqlalchemy import ColumnElement, func, or_
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.sql.book_dao import BookDAO, BookPageDAO
from app.db.sql.models.book import Book
from app.db.sql.models.enums import (
    BookStatus,
    BookVisibility,
    ExerciseStatus,
    Grade,
    Language,
    Track,
)
from app.db.sql.models.exercise import Exercise


class BookQuery(BookDAO):
    """Everything the content services need to read and write books."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)
        self.pages = BookPageDAO(session)

    @staticmethod
    def visible_to(family_id: uuid.UUID) -> ColumnElement[bool]:
        """
        Build the single visibility filter every book selection goes through.

        :param family_id: family that looks at the books.
        :return: ``family_id = :family OR visibility = 'public'``.
        """
        return or_(
            col(Book.family_id) == family_id,
            col(Book.visibility) == BookVisibility.PUBLIC,
        )

    async def get_visible(
        self, book_id: uuid.UUID, family_id: uuid.UUID
    ) -> Book | None:
        """
        Fetch a book if the family may see it.

        :param book_id: book id.
        :param family_id: family that looks at the book.
        :return: the book, or ``None`` if missing or invisible.
        """
        result = await self.session.exec(
            select(Book).where(Book.id == book_id).where(self.visible_to(family_id))
        )
        return result.first()

    async def list_visible(
        self,
        family_id: uuid.UUID,
        *,
        own: bool | None = None,
        grade: Grade | None = None,
        track: Track | None = None,
        language: Language | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Book]:
        """
        List the books a family may see.

        :param family_id: family that looks at the books.
        :param own: ``True`` keeps the family's books, ``False`` the public
            ones, ``None`` both.
        :param grade: keep only this grade.
        :param track: keep only this track.
        :param language: keep only this language.
        :param limit: page size.
        :param offset: rows to skip.
        :return: books, newest first.
        """
        query = select(Book).where(self.visible_to(family_id))
        if own is True:
            query = query.where(Book.family_id == family_id)
        elif own is False:
            query = query.where(Book.visibility == BookVisibility.PUBLIC)
        if grade is not None:
            query = query.where(Book.grade == grade)
        if track is not None:
            query = query.where(Book.track == track)
        if language is not None:
            query = query.where(Book.language == language)
        result = await self.session.exec(
            query.order_by(col(Book.created_at).desc(), col(Book.id))
            .limit(limit)
            .offset(offset)
        )
        return list(result.all())

    async def settle_ready(self, book: Book) -> bool:
        """
        Mark an importing book ready once nothing is left to extract or review.

        :param book: locked book row.
        :return: True if the book became ready.
        """
        if book.status != BookStatus.IMPORTING:
            return False
        if await self.pages.count_pending(book.id) > 0:
            return False
        candidates = await self.session.exec(
            select(func.count())
            .select_from(Exercise)
            .where(Exercise.book_id == book.id)
            .where(Exercise.family_id == book.family_id)
            .where(Exercise.status == ExerciseStatus.CANDIDATE)
        )
        if candidates.one() > 0:
            return False
        book.status = BookStatus.READY
        await self.session.flush()
        return True

    async def stuck_imports(self, older_than: timedelta) -> list[Book]:
        """
        List books whose import has not moved for a while.

        :param older_than: minimum time since the last change, by the database clock.
        :return: books still ``uploaded`` or ``importing``.
        """
        result = await self.session.exec(
            select(Book).where(
                col(Book.status).in_((BookStatus.UPLOADED, BookStatus.IMPORTING)),
                col(Book.updated_at) < func.now() - older_than,
            )
        )
        return list(result.all())

    async def find_translation(
        self, source_id: uuid.UUID, language: Language, family_id: uuid.UUID
    ) -> Book | None:
        """
        Find a family's translation of a book into a language.

        :param source_id: translated book id.
        :param language: target language.
        :param family_id: family that owns the translation.
        :return: the translated book, or ``None``.
        """
        result = await self.session.exec(
            select(Book).where(
                Book.translation_of_id == source_id,
                Book.language == language,
                Book.family_id == family_id,
            )
        )
        return result.first()

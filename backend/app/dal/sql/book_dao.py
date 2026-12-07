import uuid

from sqlalchemy import func
from sqlmodel import col, select

from app.dal.sql.base_query import BaseQuery
from app.db.sql.models.book import Book, BookPage
from app.db.sql.models.enums import PageKind


class BookDAO(BaseQuery[Book]):
    """SQL queries for books, via SQLModel."""

    _model = Book

    async def get_for_update(self, book_id: uuid.UUID) -> Book | None:
        """
        Fetch a book by id and lock its row until commit.

        :param book_id: book id.
        :return: the book with fresh column values, or ``None``.
        """
        result = await self.session.exec(
            select(Book)
            .where(Book.id == book_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return result.first()


class BookPageDAO(BaseQuery[BookPage]):
    """SQL queries for book pages, via SQLModel."""

    _model = BookPage

    async def get_for_update(self, page_id: uuid.UUID) -> BookPage | None:
        """
        Fetch a page by id and lock its row until commit.

        :param page_id: page id.
        :return: the page with fresh column values, or ``None``.
        """
        result = await self.session.exec(
            select(BookPage)
            .where(BookPage.id == page_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return result.first()

    async def get_by_no(self, book_id: uuid.UUID, page_no: int) -> BookPage | None:
        """
        Fetch a page by its number in the book.

        :param book_id: book id.
        :param page_no: 1-based page number.
        :return: the page, or ``None``.
        """
        result = await self.session.exec(
            select(BookPage)
            .where(BookPage.book_id == book_id)
            .where(BookPage.page_no == page_no)
        )
        return result.first()

    async def list_by_book(
        self, book_id: uuid.UUID, kind: PageKind | None = None
    ) -> list[BookPage]:
        """
        Fetch the pages of a book in page order.

        :param book_id: book id.
        :param kind: keep only pages of this kind.
        :return: pages ordered by number.
        """
        query = select(BookPage).where(BookPage.book_id == book_id)
        if kind is not None:
            query = query.where(BookPage.kind == kind)
        result = await self.session.exec(query.order_by(col(BookPage.page_no)))
        return list(result.all())

    async def count_pending(self, book_id: uuid.UUID) -> int:
        """
        Count the pages that were not extracted yet.

        :param book_id: book id.
        :return: number of pages without a kind.
        """
        result = await self.session.exec(
            select(func.count())
            .select_from(BookPage)
            .where(BookPage.book_id == book_id)
            .where(col(BookPage.kind).is_(None))
        )
        return result.one()

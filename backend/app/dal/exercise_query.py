"""
Router in front of the concrete exercise DAOs.

``ExerciseQuery`` inherits from ``app.dal.sql.exercise_dao.ExerciseDAO`` and
adds the visibility rule and the filtered listing.
"""

import uuid
from dataclasses import dataclass
from typing import Any

import sqlalchemy as sa
from sqlalchemy import ColumnElement, and_, func, or_
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.book_query import BookQuery
from app.dal.sql.exercise_dao import ExerciseDAO, ExerciseMediaDAO
from app.db.sql.models.book import Book
from app.db.sql.models.enums import (
    BookVisibility,
    ExerciseOrigin,
    ExerciseStatus,
    Grade,
    Language,
    Track,
)
from app.db.sql.models.exercise import Exercise, ExerciseMedia


@dataclass(frozen=True)
class ExerciseSelection:
    """Optional exercise filters; all are ANDed."""

    book_id: uuid.UUID | None = None
    book_page_id: uuid.UUID | None = None
    status: ExerciseStatus | None = None
    subject_id: int | None = None
    task_type_ids: tuple[int, ...] | None = None
    grade: Grade | None = None
    track: Track | None = None
    language: Language | None = None
    text: str | None = None


class ExerciseQuery(ExerciseDAO):
    """Everything the content services need to read and write exercises."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)
        self.media = ExerciseMediaDAO(session)

    @staticmethod
    def visible_to(family_id: uuid.UUID) -> ColumnElement[bool]:
        """
        Build the exercise visibility filter; needs ``Book`` outer-joined.

        An exercise is visible to its own family, and to everyone once it is
        approved, belongs to the book's family and its book is public. Copies
        made by other families stay private to them.

        :param family_id: family that looks at the exercises.
        :return: the filter expression.
        """
        return or_(
            col(Exercise.family_id) == family_id,
            and_(
                BookQuery.visible_to(family_id),
                col(Book.visibility) == BookVisibility.PUBLIC,
                col(Exercise.status) == ExerciseStatus.APPROVED,
                col(Exercise.family_id) == col(Book.family_id),
            ),
        )

    async def get_visible(
        self, exercise_id: uuid.UUID, family_id: uuid.UUID
    ) -> Exercise | None:
        """
        Fetch an exercise if the family may see it.

        :param exercise_id: exercise id.
        :param family_id: family that looks at the exercise.
        :return: the exercise, or ``None`` if missing or invisible.
        """
        result = await self.session.exec(
            select(Exercise)
            .outerjoin(Book, col(Book.id) == col(Exercise.book_id))
            .where(Exercise.id == exercise_id)
            .where(self.visible_to(family_id))
        )
        return result.first()

    async def list_visible(
        self,
        family_id: uuid.UUID,
        selection: ExerciseSelection,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Exercise]:
        """
        List the exercises a family may see.

        :param family_id: family that looks at the exercises.
        :param selection: filters to apply.
        :param limit: page size.
        :param offset: rows to skip.
        :return: exercises ordered by book and natural order of the number.
        """
        query = (
            select(Exercise)
            .outerjoin(Book, col(Book.id) == col(Exercise.book_id))
            .where(self.visible_to(family_id))
        )
        query = self._apply(query, selection)
        result = await self.session.exec(
            query.order_by(
                col(Exercise.book_id),
                func.length(col(Exercise.number_in_book)),
                col(Exercise.number_in_book),
                col(Exercise.id),
            )
            .limit(limit)
            .offset(offset)
        )
        return list(result.all())

    async def list_book_exercises(
        self,
        book_id: uuid.UUID,
        family_id: uuid.UUID,
        status: ExerciseStatus | None = None,
        without_answer: bool = False,
    ) -> list[Exercise]:
        """
        List the exercises a family imported from one of its books.

        :param book_id: book id.
        :param family_id: owner family of the book.
        :param status: keep only this status.
        :param without_answer: keep only exercises whose answer is ``NULL``.
        :return: exercises in natural number order.
        """
        query = (
            select(Exercise)
            .where(Exercise.book_id == book_id)
            .where(Exercise.family_id == family_id)
            .where(Exercise.origin == ExerciseOrigin.BOOK)
        )
        if status is not None:
            query = query.where(Exercise.status == status)
        if without_answer:
            # an explicit Python None is stored as JSON null, not SQL NULL
            query = query.where(
                or_(
                    col(Exercise.answer).is_(None),
                    func.jsonb_typeof(col(Exercise.answer)) == "null",
                )
            )
        result = await self.session.exec(
            query.order_by(
                func.length(col(Exercise.number_in_book)),
                col(Exercise.number_in_book),
                col(Exercise.id),
            )
        )
        return list(result.all())

    async def list_own_by_book(
        self, book_id: uuid.UUID, family_id: uuid.UUID
    ) -> list[Exercise]:
        """
        List every exercise of a family that points at a book.

        :param book_id: book id.
        :param family_id: family owning the exercises.
        :return: exercises, including edited copies.
        """
        result = await self.session.exec(
            select(Exercise)
            .where(Exercise.book_id == book_id)
            .where(Exercise.family_id == family_id)
        )
        return list(result.all())

    @staticmethod
    def _apply(query: Any, selection: ExerciseSelection) -> Any:
        """
        Add the selection filters to a query.

        :param query: select over ``Exercise``.
        :param selection: filters to apply.
        :return: the narrowed query.
        """
        if selection.book_id is not None:
            query = query.where(Exercise.book_id == selection.book_id)
        if selection.book_page_id is not None:
            query = query.where(Exercise.book_page_id == selection.book_page_id)
        if selection.status is not None:
            query = query.where(Exercise.status == selection.status)
        if selection.subject_id is not None:
            query = query.where(Exercise.subject_id == selection.subject_id)
        if selection.task_type_ids is not None:
            query = query.where(col(Exercise.task_type_id).in_(selection.task_type_ids))
        if selection.grade is not None:
            query = query.where(Exercise.grade == selection.grade)
        if selection.track is not None:
            query = query.where(Exercise.track == selection.track)
        if selection.language is not None:
            query = query.where(Exercise.language == selection.language)
        if selection.text:
            query = query.where(
                sa.cast(col(Exercise.body), sa.Text()).icontains(
                    selection.text, autoescape=True
                )
            )
        return query

    async def list_translations(
        self,
        source_id: uuid.UUID,
        family_id: uuid.UUID,
        language: Language | None = None,
    ) -> list[Exercise]:
        """
        List the translations of an exercise a family may see.

        :param source_id: translated exercise id.
        :param family_id: family that looks at the exercises.
        :param language: keep only this language.
        :return: translations ordered by language.
        """
        query = (
            select(Exercise)
            .outerjoin(Book, col(Book.id) == col(Exercise.book_id))
            .where(Exercise.translation_of_id == source_id)
            .where(self.visible_to(family_id))
        )
        if language is not None:
            query = query.where(Exercise.language == language)
        result = await self.session.exec(
            query.order_by(col(Exercise.language), col(Exercise.id))
        )
        return list(result.all())

    async def pick_candidates(
        self, family_id: uuid.UUID, criteria: PickCriteria, limit: int = 5
    ) -> list[Exercise]:
        """
        Pick random approved exercises that match what a week slot needs.

        :param family_id: family that looks at the exercises.
        :param criteria: what the slot needs.
        :param limit: how many candidates to return.
        :return: matching exercises in random order.
        """
        query = (
            select(Exercise)
            .outerjoin(Book, col(Book.id) == col(Exercise.book_id))
            .where(self.visible_to(family_id))
            .where(
                Exercise.status == ExerciseStatus.APPROVED,
                Exercise.subject_id == criteria.subject_id,
                Exercise.task_type_id == criteria.task_type_id,
                Exercise.grade == criteria.grade,
                Exercise.language == criteria.language,
                col(Exercise.level) >= criteria.level_min,
                col(Exercise.level) <= criteria.level_max,
            )
        )
        if criteria.track is not None:
            query = query.where(Exercise.track == criteria.track)
        if criteria.topic_id is not None:
            query = query.where(Exercise.topic_id == criteria.topic_id)
        if criteria.exclude_ids:
            query = query.where(col(Exercise.id).not_in(criteria.exclude_ids))
        if criteria.excluded_book_ids:
            query = query.where(
                col(Exercise.book_id).is_(None)
                | col(Exercise.book_id).not_in(criteria.excluded_book_ids)
            )
        if not criteria.use_generated:
            query = query.where(col(Exercise.book_id).is_not(None))
        result = await self.session.exec(query.order_by(func.random()).limit(limit))
        return list(result.all())

    async def media_visible(
        self, key: str, family_id: uuid.UUID, *, include_answer: bool = True
    ) -> bool:
        """
        Tell whether a storage key is a picture of an exercise the family sees.

        :param key: storage key.
        :param family_id: family that wants to read the file.
        :param include_answer: whether answer pictures count; a child's reader
            passes ``False``.
        :return: True if some visible exercise has this picture.
        """
        query = (
            select(ExerciseMedia.id)
            .join(Exercise, col(Exercise.id) == col(ExerciseMedia.exercise_id))
            .outerjoin(Book, col(Book.id) == col(Exercise.book_id))
            .where(ExerciseMedia.storage_key == key, self.visible_to(family_id))
        )
        if not include_answer:
            query = query.where(col(ExerciseMedia.is_answer).is_(False))
        result = await self.session.exec(query.limit(1))
        return result.first() is not None

    async def examples(
        self,
        family_id: uuid.UUID,
        *,
        subject_id: int,
        task_type_id: int,
        topic_id: int | None,
        grade: Grade,
        track: Track,
        language: Language,
        limit: int = 5,
    ) -> list[Exercise]:
        """
        Pick approved exercises of the same kind to show a generator the style.

        :param family_id: family that looks at the exercises.
        :param subject_id: subject id.
        :param task_type_id: task type id.
        :param topic_id: topic id; any topic if ``None``.
        :param grade: grade of the examples.
        :param track: track of the examples.
        :param language: language of the examples.
        :param limit: how many to return.
        :return: random approved exercises.
        """
        query = (
            select(Exercise)
            .outerjoin(Book, col(Book.id) == col(Exercise.book_id))
            .where(
                self.visible_to(family_id),
                Exercise.status == ExerciseStatus.APPROVED,
                Exercise.subject_id == subject_id,
                Exercise.task_type_id == task_type_id,
                Exercise.grade == grade,
                Exercise.track == track,
                Exercise.language == language,
            )
        )
        if topic_id is not None:
            query = query.where(Exercise.topic_id == topic_id)
        result = await self.session.exec(query.order_by(func.random()).limit(limit))
        return list(result.all())

    async def has_same_body(
        self, family_id: uuid.UUID, task_type_id: int, body: dict[str, Any]
    ) -> bool:
        """
        Tell whether an exercise with exactly this body is already visible.

        :param family_id: family that looks at the exercises.
        :param task_type_id: task type id.
        :param body: exercise body to look for.
        :return: True if a duplicate exists.
        """
        result = await self.session.exec(
            select(Exercise.id)
            .outerjoin(Book, col(Book.id) == col(Exercise.book_id))
            .where(
                self.visible_to(family_id),
                Exercise.task_type_id == task_type_id,
                col(Exercise.body) == body,
            )
            .limit(1)
        )
        return result.first() is not None


@dataclass(frozen=True)
class PickCriteria:
    """What one week slot looks for in the base of approved exercises."""

    subject_id: int
    task_type_id: int
    grade: Grade
    language: Language
    track: Track | None
    topic_id: int | None
    level_min: int
    level_max: int
    exclude_ids: frozenset[uuid.UUID] = frozenset()
    excluded_book_ids: frozenset[uuid.UUID] = frozenset()
    use_generated: bool = True

import uuid
from collections.abc import Collection

from sqlalchemy import delete
from sqlmodel import col, select

from app.dal.sql.base_query import BaseQuery
from app.db.sql.models.exercise import Exercise, ExerciseMedia


class ExerciseDAO(BaseQuery[Exercise]):
    """SQL queries for exercises, via SQLModel."""

    _model = Exercise

    async def get_for_update(self, exercise_id: uuid.UUID) -> Exercise | None:
        """
        Fetch an exercise by id and lock its row until commit.

        :param exercise_id: exercise id.
        :return: the exercise with fresh column values, or ``None``.
        """
        result = await self.session.exec(
            select(Exercise)
            .where(Exercise.id == exercise_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return result.first()

    async def list_by_ids(self, ids: Collection[uuid.UUID]) -> list[Exercise]:
        """
        Fetch exercises by id.

        :param ids: exercise ids.
        :return: the existing ones, in no particular order.
        """
        if not ids:
            return []
        result = await self.session.exec(
            select(Exercise).where(col(Exercise.id).in_(ids))
        )
        return list(result.all())


class ExerciseMediaDAO(BaseQuery[ExerciseMedia]):
    """SQL queries for exercise media, via SQLModel."""

    _model = ExerciseMedia

    async def list_by_exercises(
        self, ids: Collection[uuid.UUID], *, answer: bool | None = None
    ) -> list[ExerciseMedia]:
        """
        Fetch the media rows of exercises.

        :param ids: exercise ids.
        :param answer: ``True`` for answer pictures only, ``False`` for the
            pictures of the condition only, ``None`` for both.
        :return: media ordered by exercise and position.
        """
        if not ids:
            return []
        query = select(ExerciseMedia).where(col(ExerciseMedia.exercise_id).in_(ids))
        if answer is not None:
            query = query.where(col(ExerciseMedia.is_answer) == answer)
        result = await self.session.exec(
            query.order_by(col(ExerciseMedia.exercise_id), col(ExerciseMedia.position))
        )
        return list(result.all())

    async def delete_by_exercises(
        self, ids: Collection[uuid.UUID], *, answer: bool | None = None
    ) -> None:
        """
        Delete the media rows of exercises.

        :param ids: exercise ids.
        :param answer: ``True`` for answer pictures only, ``False`` for the
            pictures of the condition only, ``None`` for both.
        """
        if ids:
            statement = delete(ExerciseMedia).where(
                col(ExerciseMedia.exercise_id).in_(ids)
            )
            if answer is not None:
                statement = statement.where(col(ExerciseMedia.is_answer) == answer)
            await self.session.exec(statement)

    async def keys_in_use(self, keys: Collection[str]) -> set[str]:
        """
        Tell which storage keys some media row still points at.

        :param keys: storage keys to look for.
        :return: the subset that is referenced.
        """
        if not keys:
            return set()
        result = await self.session.exec(
            select(ExerciseMedia.storage_key).where(
                col(ExerciseMedia.storage_key).in_(keys)
            )
        )
        return set(result.all())

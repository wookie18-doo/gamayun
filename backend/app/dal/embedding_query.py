import uuid
from collections.abc import Sequence

from sqlalchemy import delete, exists
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.sql.base_query import BaseQuery
from app.db.sql.models.enums import EmbeddingPurpose
from app.db.sql.models.exercise import Exercise, ExerciseEmbedding


class EmbeddingQuery(BaseQuery[ExerciseEmbedding]):
    """Embeddings of retelling texts, one set per exercise."""

    _model = ExerciseEmbedding

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def for_exercise(self, exercise_id: uuid.UUID) -> list[ExerciseEmbedding]:
        """
        List the stored embeddings of an exercise.

        :param exercise_id: exercise id.
        :return: the full-text row first, then the sentence rows in order.
        """
        result = await self.session.exec(
            select(ExerciseEmbedding)
            .where(ExerciseEmbedding.exercise_id == exercise_id)
            .order_by(col(ExerciseEmbedding.purpose), col(ExerciseEmbedding.idx))
        )
        return list(result.all())

    async def replace(
        self,
        exercise_id: uuid.UUID,
        *,
        model: str,
        dim: int,
        full: tuple[str, Sequence[float]],
        sentences: Sequence[tuple[str, Sequence[float]]],
    ) -> None:
        """
        Replace the embeddings of an exercise.

        :param exercise_id: exercise id.
        :param model: embedding model name.
        :param dim: vector length.
        :param full: text and vector of the whole text.
        :param sentences: text and vector of each sentence in order.
        """
        await self.session.exec(  # type: ignore[call-overload]
            delete(ExerciseEmbedding).where(
                col(ExerciseEmbedding.exercise_id) == exercise_id
            )
        )
        rows = [(EmbeddingPurpose.FULL, 0, *full)]
        rows.extend(
            (EmbeddingPurpose.SENTENCE, index, text, vector)
            for index, (text, vector) in enumerate(sentences)
        )
        for purpose, idx, text, vector in rows:
            self.session.add(
                ExerciseEmbedding(
                    exercise_id=exercise_id,
                    purpose=purpose,
                    idx=idx,
                    text=text,
                    model=model,
                    dim=dim,
                    vector=list(vector),
                )
            )
        await self.session.flush()

    async def stale_exercises(
        self, subject_id: int, model: str, dim: int
    ) -> list[uuid.UUID]:
        """
        List the exercises of a subject without up-to-date embeddings.

        :param subject_id: subject id, the retelling subject.
        :param model: current embedding model.
        :param dim: current vector length.
        :return: exercise ids lacking a full-text embedding of this model and size.
        """
        current = exists().where(
            col(ExerciseEmbedding.exercise_id) == col(Exercise.id),
            ExerciseEmbedding.purpose == EmbeddingPurpose.FULL,
            ExerciseEmbedding.model == model,
            ExerciseEmbedding.dim == dim,
        )
        result = await self.session.exec(
            select(Exercise.id)
            .where(Exercise.subject_id == subject_id, ~current)
            .order_by(col(Exercise.id))
        )
        return list(result.all())


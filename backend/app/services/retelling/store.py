import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.embedding_query import EmbeddingQuery
from app.db.sql.models.enums import EmbeddingPurpose


@dataclass(frozen=True)
class SourceEmbeddings:
    """Stored embeddings of a retelling source text."""

    model: str
    dim: int
    full: list[float]
    sentences: list[tuple[str, list[float]]]


class EmbeddingStore:
    """Reads stored embeddings with one short session per call."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = session_factory

    async def load(self, exercise_id: uuid.UUID) -> SourceEmbeddings | None:
        """
        Load the stored embeddings of an exercise.

        :param exercise_id: exercise id.
        :return: the embeddings, or ``None`` if they have not been computed.
        """
        async with self._factory() as session:
            rows = await EmbeddingQuery(session).for_exercise(exercise_id)
        full = next((row for row in rows if row.purpose == EmbeddingPurpose.FULL), None)
        if full is None:
            return None
        sentences = [
            (row.text, list(row.vector))
            for row in rows
            if row.purpose == EmbeddingPurpose.SENTENCE
        ]
        return SourceEmbeddings(
            model=full.model, dim=full.dim, full=list(full.vector), sentences=sentences
        )

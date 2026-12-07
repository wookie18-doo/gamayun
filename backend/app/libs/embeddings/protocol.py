from collections.abc import Sequence
from typing import Protocol


class Embedder(Protocol):
    """Turns texts into vectors."""

    @property
    def model(self) -> str:
        """Embedding model name."""

    @property
    def dim(self) -> int:
        """Vector dimensionality."""

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """
        Embed texts.

        :param texts: texts to embed.
        :return: one vector per text, in order.
        """

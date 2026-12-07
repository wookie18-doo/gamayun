from collections.abc import Sequence

from openai import AsyncOpenAI, OpenAIError

from app.libs.embeddings.errors import EmbeddingError


class OpenRouterEmbedder:
    """Embedder talking to OpenRouter through the OpenAI SDK."""

    def __init__(
        self,
        client: AsyncOpenAI,
        *,
        model: str,
        dim: int,
        batch_size: int = 64,
        timeout_s: float = 60.0,
    ) -> None:
        """
        Create the embedder.

        :param client: SDK client (its own retry policy applies).
        :param model: embedding model name.
        :param dim: requested vector dimensionality.
        :param batch_size: maximum texts per request.
        :param timeout_s: per-request timeout in seconds.
        """
        self._client = client
        self._model = model
        self._dim = dim
        self._batch_size = batch_size
        self._timeout_s = timeout_s

    @property
    def model(self) -> str:
        """Embedding model name."""
        return self._model

    @property
    def dim(self) -> int:
        """Vector dimensionality."""
        return self._dim

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """
        Embed texts in batches.

        :param texts: texts to embed.
        :raises EmbeddingError: on API failure or a malformed response.
        :return: one vector per text, in order.
        """
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            batch = list(texts[start : start + self._batch_size])
            vectors.extend(await self._embed_batch(batch))
        return vectors

    async def _embed_batch(self, batch: list[str]) -> list[list[float]]:
        """
        Embed one batch.

        :param batch: texts of one request.
        :raises EmbeddingError: on API failure or a malformed response.
        :return: vectors in input order.
        """
        try:
            response = await self._client.embeddings.create(
                model=self._model,
                input=batch,
                dimensions=self._dim,
                encoding_format="float",
                timeout=self._timeout_s,
            )
        except OpenAIError as exc:
            raise EmbeddingError(f"embedding request failed: {exc}") from exc
        items = sorted(response.data, key=lambda item: item.index)
        if len(items) != len(batch):
            raise EmbeddingError("embedding count does not match input count")
        vectors = [list(item.embedding) for item in items]
        if any(len(vector) != self._dim for vector in vectors):
            raise EmbeddingError(f"embedding dimension is not {self._dim}")
        return vectors

    async def aclose(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.close()

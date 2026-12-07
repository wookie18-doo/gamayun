import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from openai import AsyncOpenAI

from app.libs.embeddings.errors import EmbeddingError
from app.libs.embeddings.openrouter import OpenRouterEmbedder

DIM = 4


def make_embedder(
    handler: Callable[[httpx.Request], httpx.Response],
    batch_size: int = 2,
) -> OpenRouterEmbedder:
    """Build an embedder whose HTTP calls go to the handler."""
    client = AsyncOpenAI(
        api_key="key",
        base_url="https://emb.test/api/v1",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        max_retries=0,
    )
    return OpenRouterEmbedder(client, model="m", dim=DIM, batch_size=batch_size)


def respond(request: httpx.Request) -> httpx.Response:
    """Answer with vector [index]*DIM per input, in reverse order."""
    body = json.loads(request.content)
    data = [
        {"object": "embedding", "index": i, "embedding": [float(i)] * DIM}
        for i in range(len(body["input"]))
    ]
    data.reverse()
    return httpx.Response(200, json={"object": "list", "model": "m", "data": data})


async def test_batches_and_preserves_order() -> None:
    """Batches and preserves order."""
    requests: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return respond(request)

    embedder = make_embedder(handler, batch_size=2)

    vectors = await embedder.embed(["a", "b", "c"])

    assert [r["input"] for r in requests] == [["a", "b"], ["c"]]
    assert vectors == [[0.0] * DIM, [1.0] * DIM, [0.0] * DIM]


async def test_passes_model_and_dimensions() -> None:
    """Passes model and dimensions."""
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return respond(request)

    embedder = make_embedder(handler)

    await embedder.embed(["a"])

    assert seen[0]["model"] == "m"
    assert seen[0]["dimensions"] == DIM
    assert embedder.model == "m"
    assert embedder.dim == DIM


async def test_empty_input_makes_no_request() -> None:
    """Empty input makes no request."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no request expected")

    assert await make_embedder(handler).embed([]) == []


async def test_wrong_dimension_raises() -> None:
    """Wrong dimension raises."""

    def handler(request: httpx.Request) -> httpx.Response:
        data = [{"object": "embedding", "index": 0, "embedding": [1.0]}]
        return httpx.Response(200, json={"object": "list", "model": "m", "data": data})

    with pytest.raises(EmbeddingError):
        await make_embedder(handler).embed(["a"])


async def test_api_error_is_mapped() -> None:
    """Api error is mapped."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": {"message": "boom"}})

    with pytest.raises(EmbeddingError):
        await make_embedder(handler).embed(["a"])

import json
from typing import Any

import httpx
import pytest
from openai import AsyncOpenAI
from pydantic import BaseModel

from app.libs.llm.errors import LLMError
from app.libs.llm.openrouter import OpenRouterLLM
from app.libs.llm.protocol import LlmUsage


class Verdict(BaseModel):
    """Sample structured answer."""

    ok: bool
    score: int


def completion(content: str, *, cost: float | None = None) -> httpx.Response:
    """Build a chat completion response."""
    usage: dict[str, Any] = {
        "prompt_tokens": 11,
        "completion_tokens": 7,
        "total_tokens": 18,
    }
    if cost is not None:
        usage["cost"] = cost
    return httpx.Response(
        200,
        json={
            "id": "c1",
            "object": "chat.completion",
            "created": 0,
            "model": "m",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": content},
                },
            ],
            "usage": usage,
        },
    )


class Harness:
    """LLM client wired to a scripted HTTP handler."""

    def __init__(self, responses: list[httpx.Response]) -> None:
        self.responses = responses
        self.requests: list[dict[str, Any]] = []
        self.usages: list[LlmUsage] = []
        self.sleeps: list[float] = []
        client = AsyncOpenAI(
            api_key="key",
            base_url="https://llm.test/api/v1",
            http_client=httpx.AsyncClient(
                transport=httpx.MockTransport(self._handle),
            ),
            max_retries=0,
        )
        self.llm = OpenRouterLLM(
            client,
            on_usage=self._on_usage,
            backoff_base_s=0.5,
            sleep=self._sleep,
        )

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(json.loads(request.content))
        return self.responses.pop(0)

    async def _on_usage(self, usage: LlmUsage) -> None:
        self.usages.append(usage)

    async def _sleep(self, delay: float) -> None:
        self.sleeps.append(delay)

    async def ask(self, **extra: Any) -> Verdict:
        """Run a complete_json call with fixed arguments."""
        return await self.llm.complete_json(
            model="m",
            system="sys",
            user="usr",
            schema=Verdict,
            purpose="check",
            **extra,
        )


async def test_valid_json_is_validated() -> None:
    """Valid json is validated."""
    harness = Harness([completion('{"ok": true, "score": 5}')])

    result = await harness.ask()

    assert result == Verdict(ok=True, score=5)
    body = harness.requests[0]
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["name"] == "Verdict"
    assert body["messages"][0] == {"role": "system", "content": "sys"}
    assert body["messages"][1] == {"role": "user", "content": "usr"}


async def test_code_fence_is_tolerated() -> None:
    """Code fence is tolerated."""
    harness = Harness([completion('```json\n{"ok": false, "score": 1}\n```')])

    assert await harness.ask() == Verdict(ok=False, score=1)


async def test_invalid_json_retried_once_then_succeeds() -> None:
    """Invalid json retried once then succeeds."""
    harness = Harness([completion("nope"), completion('{"ok": true, "score": 2}')])

    result = await harness.ask()

    assert result.score == 2
    assert len(harness.requests) == 2


async def test_invalid_json_twice_raises() -> None:
    """Invalid json twice raises."""
    harness = Harness([completion("nope"), completion('{"ok": "maybe"}')])

    with pytest.raises(LLMError):
        await harness.ask()

    assert len(harness.requests) == 2


async def test_rate_limit_is_retried_with_backoff() -> None:
    """Rate limit is retried with backoff."""
    harness = Harness(
        [
            httpx.Response(429, json={"error": {"message": "slow down"}}),
            httpx.Response(503, json={"error": {"message": "down"}}),
            completion('{"ok": true, "score": 3}'),
        ],
    )

    result = await harness.ask()

    assert result.score == 3
    assert harness.sleeps == [0.5, 1.0]
    assert len(harness.requests) == 3


async def test_transient_errors_exhaust_attempts() -> None:
    """Transient errors exhaust attempts."""
    harness = Harness(
        [httpx.Response(429, json={"error": {"message": "x"}}) for _ in range(3)],
    )

    with pytest.raises(LLMError):
        await harness.ask()

    assert len(harness.requests) == 3


async def test_client_error_is_not_retried() -> None:
    """Client error is not retried."""
    harness = Harness([httpx.Response(401, json={"error": {"message": "bad key"}})])

    with pytest.raises(LLMError):
        await harness.ask()

    assert len(harness.requests) == 1


async def test_schema_rejection_falls_back_to_json_object() -> None:
    """Schema rejection falls back to json object."""
    harness = Harness(
        [
            httpx.Response(400, json={"error": {"message": "unsupported"}}),
            completion('{"ok": true, "score": 9}'),
        ],
    )

    result = await harness.ask()

    assert result.score == 9
    fallback = harness.requests[1]
    assert fallback["response_format"] == {"type": "json_object"}
    assert "score" in fallback["messages"][0]["content"]


async def test_usage_callback_receives_accounting() -> None:
    """Usage callback receives accounting."""
    harness = Harness([completion('{"ok": true, "score": 1}', cost=0.002)])

    await harness.ask()

    [usage] = harness.usages
    assert usage.purpose == "check"
    assert usage.model == "m"
    assert usage.tokens_in == 11
    assert usage.tokens_out == 7
    assert usage.cost == 0.002
    assert usage.latency_ms >= 0
    assert usage.family_id is None


async def test_images_are_sent_as_data_urls() -> None:
    """Images are sent as data urls."""
    harness = Harness([completion('{"ok": true, "score": 1}')])

    await harness.ask(images=[b"\x89PNGdata", b"\xff\xd8jpeg"])

    content = harness.requests[0]["messages"][1]["content"]
    assert content[0] == {"type": "text", "text": "usr"}
    urls = [part["image_url"]["url"] for part in content[1:]]
    assert urls[0].startswith("data:image/png;base64,")
    assert urls[1].startswith("data:image/jpeg;base64,")


async def test_complete_text_returns_content() -> None:
    """Complete text returns content."""
    harness = Harness([completion("hello")])

    text = await harness.llm.complete_text(
        model="m",
        system="s",
        user="u",
        purpose="translate",
    )

    assert text == "hello"
    assert "response_format" not in harness.requests[0]


async def test_complete_text_empty_raises() -> None:
    """Complete text empty raises."""
    harness = Harness([completion("")])

    with pytest.raises(LLMError):
        await harness.llm.complete_text(
            model="m",
            system="s",
            user="u",
            purpose="translate",
        )

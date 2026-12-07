import asyncio
import base64
import json
import time
from collections.abc import Awaitable, Callable, Sequence
from typing import Any
from uuid import UUID

from loguru import logger
from openai import (
    APIConnectionError,
    APIStatusError,
    AsyncOpenAI,
    OpenAIError,
    RateLimitError,
)
from pydantic import BaseModel, ValidationError

from app.libs.llm.errors import LLMError
from app.libs.llm.protocol import LlmUsage, UsageCallback

_JPEG_MAGIC = b"\xff\xd8"
_SERVER_ERROR = 500
_BAD_REQUEST = 400
_JSON_ATTEMPTS = 2


class _SchemaRejectedError(Exception):
    """The provider refused the json_schema response format."""


class OpenRouterLLM:
    """LLMClient talking to OpenRouter through the OpenAI SDK."""

    def __init__(
        self,
        client: AsyncOpenAI,
        *,
        max_concurrency: int = 4,
        timeout_s: float = 120.0,
        on_usage: UsageCallback | None = None,
        max_attempts: int = 3,
        backoff_base_s: float = 1.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        """
        Create the client.

        :param client: SDK client (should be built with ``max_retries=0``).
        :param max_concurrency: maximum parallel requests.
        :param timeout_s: per-request timeout in seconds.
        :param on_usage: awaited after every successful API call.
        :param max_attempts: attempts per request on transient errors.
        :param backoff_base_s: first backoff delay, doubled on each retry.
        :param sleep: awaitable sleep, replaceable in tests.
        """
        self._client = client
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._timeout_s = timeout_s
        self._on_usage = on_usage
        self._max_attempts = max_attempts
        self._backoff_base_s = backoff_base_s
        self._sleep = sleep
        self._json_object_models: set[str] = set()

    async def complete_json[T: BaseModel](
        self,
        *,
        model: str,
        system: str,
        user: str,
        schema: type[T],
        images: Sequence[bytes] = (),
        purpose: str,
        family_id: UUID | None = None,
        ref_id: UUID | None = None,
    ) -> T:
        """
        Get a JSON answer validated against the schema.

        :param model: model name.
        :param system: system prompt.
        :param user: user prompt.
        :param schema: Pydantic model the answer must satisfy.
        :param images: images attached to the user message.
        :param purpose: accounting label of the call.
        :param family_id: family the call is made for.
        :param ref_id: id of the entity the call is about.
        :raises LLMError: on API failure or twice-invalid output.
        :return: validated answer.
        """
        last_error: ValidationError | None = None
        for _ in range(_JSON_ATTEMPTS):
            content = await self._json_request(
                model=model,
                system=system,
                user=user,
                schema=schema,
                images=images,
                purpose=purpose,
                family_id=family_id,
                ref_id=ref_id,
            )
            try:
                return schema.model_validate_json(_strip_fence(content))
            except ValidationError as exc:
                last_error = exc
                logger.warning("LLM returned invalid JSON for {}", purpose)
        raise LLMError(f"invalid JSON from {model} for {purpose}") from last_error

    async def complete_text(
        self,
        *,
        model: str,
        system: str,
        user: str,
        images: Sequence[bytes] = (),
        purpose: str,
        family_id: UUID | None = None,
        ref_id: UUID | None = None,
    ) -> str:
        """
        Get a free-text answer.

        :param model: model name.
        :param system: system prompt.
        :param user: user prompt.
        :param images: images attached to the user message.
        :param purpose: accounting label of the call.
        :param family_id: family the call is made for.
        :param ref_id: id of the entity the call is about.
        :raises LLMError: on API failure or empty answer.
        :return: answer text.
        """
        content = await self._request(
            model=model,
            messages=_messages(system, user, images),
            response_format=None,
            purpose=purpose,
            family_id=family_id,
            ref_id=ref_id,
        )
        if not content:
            raise LLMError(f"empty answer from {model} for {purpose}")
        return content

    async def _json_request[T: BaseModel](
        self,
        *,
        model: str,
        system: str,
        user: str,
        schema: type[T],
        images: Sequence[bytes],
        purpose: str,
        family_id: UUID | None,
        ref_id: UUID | None,
    ) -> str:
        """
        Request JSON, falling back to json_object if json_schema is refused.

        :param model: model name.
        :param system: system prompt.
        :param user: user prompt.
        :param schema: Pydantic model describing the answer.
        :param images: images attached to the user message.
        :param purpose: accounting label of the call.
        :param family_id: family the call is made for.
        :param ref_id: id of the entity the call is about.
        :return: raw answer text.
        """
        if model not in self._json_object_models:
            try:
                return await self._request(
                    model=model,
                    messages=_messages(system, user, images),
                    response_format={
                        "type": "json_schema",
                        "json_schema": {
                            "name": schema.__name__,
                            "strict": False,
                            "schema": schema.model_json_schema(),
                        },
                    },
                    purpose=purpose,
                    family_id=family_id,
                    ref_id=ref_id,
                )
            except _SchemaRejectedError:
                self._json_object_models.add(model)
        hint = json.dumps(schema.model_json_schema())
        return await self._request(
            model=model,
            messages=_messages(
                f"{system}\n\nAnswer with a JSON object matching this schema:\n{hint}",
                user,
                images,
            ),
            response_format={"type": "json_object"},
            purpose=purpose,
            family_id=family_id,
            ref_id=ref_id,
        )

    async def _request(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        response_format: dict[str, Any] | None,
        purpose: str,
        family_id: UUID | None,
        ref_id: UUID | None,
    ) -> str:
        """
        Call the API with retries on transient errors.

        :param model: model name.
        :param messages: chat messages.
        :param response_format: ``response_format`` parameter, if any.
        :param purpose: accounting label of the call.
        :param family_id: family the call is made for.
        :param ref_id: id of the entity the call is about.
        :raises _SchemaRejectedError: if json_schema is refused with a 400.
        :raises LLMError: on a permanent error or exhausted retries.
        :return: answer text, empty if the model returned none.
        """
        params: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "timeout": self._timeout_s,
            "extra_body": {"usage": {"include": True}},
        }
        if response_format is not None:
            params["response_format"] = response_format
        for attempt in range(1, self._max_attempts + 1):
            started = time.monotonic()
            try:
                async with self._semaphore:
                    response = await self._client.chat.completions.create(**params)
            except OpenAIError as exc:
                if _is_schema_rejection(exc, response_format):
                    raise _SchemaRejectedError from exc
                if not _is_transient(exc) or attempt == self._max_attempts:
                    raise LLMError(f"{purpose} failed on {model}: {exc}") from exc
                await self._sleep(self._backoff_base_s * 2 ** (attempt - 1))
                continue
            await self._report(
                response.usage,
                purpose=purpose,
                model=model,
                started=started,
                family_id=family_id,
                ref_id=ref_id,
            )
            if not response.choices:
                return ""
            return response.choices[0].message.content or ""
        raise LLMError(f"{purpose} failed on {model}")

    async def _report(
        self,
        usage: Any,
        *,
        purpose: str,
        model: str,
        started: float,
        family_id: UUID | None,
        ref_id: UUID | None,
    ) -> None:
        """
        Pass accounting data to the usage callback.

        :param usage: SDK usage object, if the API returned one.
        :param purpose: accounting label of the call.
        :param model: model name.
        :param started: monotonic start time of the call.
        :param family_id: family the call is made for.
        :param ref_id: id of the entity the call is about.
        """
        if self._on_usage is None:
            return
        extra = (usage.model_extra or {}) if usage is not None else {}
        record = LlmUsage(
            purpose=purpose,
            model=model,
            tokens_in=usage.prompt_tokens if usage is not None else 0,
            tokens_out=usage.completion_tokens if usage is not None else 0,
            cost=extra.get("cost"),
            latency_ms=int((time.monotonic() - started) * 1000),
            family_id=family_id,
            ref_id=ref_id,
        )
        try:
            await self._on_usage(record)
        except Exception:
            logger.exception("LLM usage callback failed")

    async def aclose(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.close()


def _is_transient(exc: OpenAIError) -> bool:
    """
    Tell whether a failed request is worth retrying.

    :param exc: SDK error.
    :return: True for network errors, 429 and 5xx.
    """
    if isinstance(exc, APIConnectionError | RateLimitError):
        return True
    return isinstance(exc, APIStatusError) and exc.status_code >= _SERVER_ERROR


def _is_schema_rejection(
    exc: OpenAIError,
    response_format: dict[str, Any] | None,
) -> bool:
    """
    Tell whether the provider refused the json_schema response format.

    :param exc: SDK error.
    :param response_format: format sent with the request.
    :return: True for a 400 on a json_schema request.
    """
    return (
        response_format is not None
        and response_format.get("type") == "json_schema"
        and isinstance(exc, APIStatusError)
        and exc.status_code == _BAD_REQUEST
    )


def _messages(
    system: str,
    user: str,
    images: Sequence[bytes],
) -> list[dict[str, Any]]:
    """
    Build chat messages, attaching images as data URLs.

    :param system: system prompt.
    :param user: user prompt.
    :param images: images attached to the user message.
    :return: chat messages.
    """
    content: str | list[dict[str, Any]] = user
    if images:
        content = [{"type": "text", "text": user}]
        for image in images:
            mime = "image/jpeg" if image.startswith(_JPEG_MAGIC) else "image/png"
            encoded = base64.b64encode(image).decode()
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime};base64,{encoded}"},
                },
            )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": content},
    ]


def _strip_fence(text: str) -> str:
    """
    Remove a Markdown code fence some models wrap JSON in.

    :param text: raw model answer.
    :return: answer without the fence.
    """
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[-1].removesuffix("```")
    return stripped.strip()

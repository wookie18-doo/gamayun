from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel


@dataclass(frozen=True)
class LlmUsage:
    """Accounting data for one LLM API call."""

    purpose: str
    model: str
    tokens_in: int
    tokens_out: int
    cost: float | None
    latency_ms: int
    family_id: UUID | None
    ref_id: UUID | None


UsageCallback = Callable[[LlmUsage], Awaitable[None]]


class LLMClient(Protocol):
    """Chat completion client with structured output."""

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
        Ask the model for a JSON answer validated against a schema.

        :param model: model name.
        :param system: system prompt.
        :param user: user prompt.
        :param schema: Pydantic model the answer must satisfy.
        :param images: images attached to the user message.
        :param purpose: accounting label of the call.
        :param family_id: family the call is made for.
        :param ref_id: id of the entity the call is about.
        """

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
        Ask the model for a free-text answer.

        :param model: model name.
        :param system: system prompt.
        :param user: user prompt.
        :param images: images attached to the user message.
        :param purpose: accounting label of the call.
        :param family_id: family the call is made for.
        :param ref_id: id of the entity the call is about.
        """

from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from app.bot import texts

MAX_UPDATES = 20
WINDOW_SECONDS = 10


class UpdateCounter(Protocol):
    """Expiring counter, e.g. :class:`RedisService`."""

    async def incr_with_ttl(self, key: str, ttl_seconds: int) -> int:
        """
        Increment a counter that expires after the first hit.

        :param key: counter key.
        :param ttl_seconds: lifetime of the counter.
        :return: the counter value after the increment.
        """
        ...


class ThrottlingMiddleware(BaseMiddleware):
    """Drop updates of users who send too many of them."""

    def __init__(
        self,
        counter: UpdateCounter,
        max_updates: int = MAX_UPDATES,
        window_seconds: int = WINDOW_SECONDS,
    ) -> None:
        self.counter = counter
        self.max_updates = max_updates
        self.window_seconds = window_seconds

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        """
        Run the handler unless the sender exceeded the limit.

        The warning is sent once per window, further updates are dropped.

        :param handler: next handler in the chain.
        :param event: incoming event.
        :param data: handler data.
        :return: handler result, or None when the update was dropped.
        """
        sender = getattr(event, "from_user", None)
        if sender is None:
            return await handler(event, data)
        count = await self.counter.incr_with_ttl(
            f"bot:throttle:{sender.id}", self.window_seconds
        )
        if count <= self.max_updates:
            return await handler(event, data)
        if count == self.max_updates + 1:
            answer = getattr(event, "answer", None)
            if answer is not None:
                await answer(texts.THROTTLED)
        return None

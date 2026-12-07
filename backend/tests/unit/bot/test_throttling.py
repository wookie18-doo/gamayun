from typing import Any
from unittest.mock import AsyncMock, MagicMock

from aiogram.types import Message

from app.bot import texts
from app.bot.middlewares.throttling import ThrottlingMiddleware


def _event() -> Any:
    event = MagicMock(spec=Message)
    event.from_user = MagicMock(id=7)
    event.answer = AsyncMock()
    return event


async def test_throttling_passes_updates_under_the_limit() -> None:
    """Updates up to the limit reach the handler; the key is per user."""
    counter = MagicMock()
    counter.incr_with_ttl = AsyncMock(return_value=2)
    handler = AsyncMock(return_value="ok")
    event = _event()

    result = await ThrottlingMiddleware(counter, 2, 10)(handler, event, {})

    assert result == "ok"
    counter.incr_with_ttl.assert_awaited_once_with("bot:throttle:7", 10)
    event.answer.assert_not_awaited()


async def test_throttling_warns_once_then_drops_silently() -> None:
    """The first excess update gets a warning, later ones are just dropped."""
    counter = MagicMock()
    counter.incr_with_ttl = AsyncMock(side_effect=[3, 4])
    handler = AsyncMock()
    event = _event()
    middleware = ThrottlingMiddleware(counter, 2, 10)

    assert await middleware(handler, event, {}) is None
    assert await middleware(handler, event, {}) is None

    handler.assert_not_awaited()
    event.answer.assert_awaited_once_with(texts.THROTTLED)


async def test_throttling_ignores_events_without_sender() -> None:
    """No sender -> nothing to count, handler runs."""
    counter = MagicMock()
    counter.incr_with_ttl = AsyncMock()
    event = _event()
    event.from_user = None
    handler = AsyncMock(return_value=1)

    assert await ThrottlingMiddleware(counter)(handler, event, {}) == 1
    counter.incr_with_ttl.assert_not_awaited()

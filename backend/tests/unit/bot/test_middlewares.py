from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.types import Message

from app.bot.middlewares.db_session import DbSessionMiddleware
from app.bot.middlewares.errors import GENERIC_ERROR_TEXT, ErrorMiddleware
from app.services.errors import DomainError


class _FakeFactory:
    """Session factory yielding one mock session."""

    def __init__(self) -> None:
        self.session = MagicMock()
        self.session.commit = AsyncMock()
        self.session.rollback = AsyncMock()

    def __call__(self) -> _FakeFactory:
        return self

    async def __aenter__(self) -> MagicMock:
        return self.session

    async def __aexit__(self, *exc_info: object) -> None:
        return None


def _event() -> Any:
    event = MagicMock(spec=Message)
    event.answer = AsyncMock()
    return event


async def test_db_session_middleware_commits_on_success() -> None:
    """Handler gets the session and it is committed afterwards."""
    factory = _FakeFactory()
    data: dict[str, Any] = {}
    handler = AsyncMock(return_value="ok")

    result = await DbSessionMiddleware(factory)(handler, _event(), data)  # type: ignore[arg-type]

    assert result == "ok"
    assert data["session"] is factory.session
    factory.session.commit.assert_awaited_once()
    factory.session.rollback.assert_not_awaited()


async def test_db_session_middleware_rolls_back_on_error() -> None:
    """A handler error rolls back, does not commit, and propagates."""
    factory = _FakeFactory()
    handler = AsyncMock(side_effect=RuntimeError("boom"))

    with pytest.raises(RuntimeError, match="boom"):
        await DbSessionMiddleware(factory)(handler, _event(), {})  # type: ignore[arg-type]

    factory.session.rollback.assert_awaited_once()
    factory.session.commit.assert_not_awaited()


async def test_error_middleware_answers_domain_error() -> None:
    """A domain error message is sent to the user."""
    event = _event()
    handler = AsyncMock(side_effect=DomainError("нельзя"))

    await ErrorMiddleware()(handler, event, {})

    event.answer.assert_awaited_once_with("нельзя")


async def test_error_middleware_hides_unexpected_error() -> None:
    """Unexpected errors produce a generic answer and are not re-raised."""
    event = _event()
    handler = AsyncMock(side_effect=RuntimeError("secret detail"))

    await ErrorMiddleware()(handler, event, {})

    event.answer.assert_awaited_once_with(GENERIC_ERROR_TEXT)


async def test_error_middleware_passes_result_through() -> None:
    """Without errors the handler result is returned untouched."""
    event = _event()
    handler = AsyncMock(return_value=42)

    assert await ErrorMiddleware()(handler, event, {}) == 42
    event.answer.assert_not_awaited()


async def test_error_outside_db_session_rolls_back_and_answers() -> None:
    """Composed chain: a failing handler rolls back, never commits, answers."""
    factory = _FakeFactory()
    event = _event()
    failing = AsyncMock(side_effect=RuntimeError("boom"))
    db_middleware = DbSessionMiddleware(factory)

    async def inner(ev: Any, data: dict[str, Any]) -> Any:
        return await db_middleware(failing, ev, data)

    await ErrorMiddleware()(inner, event, {})

    factory.session.rollback.assert_awaited_once()
    factory.session.commit.assert_not_awaited()
    event.answer.assert_awaited_once_with(GENERIC_ERROR_TEXT)

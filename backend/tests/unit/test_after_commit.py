from collections.abc import Callable, Coroutine
from types import SimpleNamespace
from typing import Any, cast

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from app.api.dependencies.db import get_db_session
from app.bot.middlewares.db_session import DbSessionMiddleware
from app.services.after_commit import register_after_commit, run_after_commit
from app.tasks.dependencies import get_task_session


class _FakeSession:
    """Session double that logs commit and rollback into a shared list."""

    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.info: dict[str, Any] = {}

    async def commit(self) -> None:
        self.events.append("commit")

    async def rollback(self) -> None:
        self.events.append("rollback")


class _Factory:
    """Session factory yielding one fake session."""

    def __init__(self, session: _FakeSession) -> None:
        self.session = session

    def __call__(self) -> _Factory:
        return self

    async def __aenter__(self) -> _FakeSession:
        return self.session

    async def __aexit__(self, *exc_info: object) -> None:
        return None


def _as_session(session: _FakeSession) -> AsyncSession:
    return cast(AsyncSession, session)


def _recorder(events: list[str], name: str) -> Callable[[], Coroutine[Any, Any, None]]:
    async def callback() -> None:
        events.append(name)

    return callback


async def test_callbacks_run_once_in_order() -> None:
    """Registered callbacks run in order and are cleared afterwards."""
    events: list[str] = []
    session = _as_session(_FakeSession(events))
    register_after_commit(session, _recorder(events, "a"))
    register_after_commit(session, _recorder(events, "b"))

    await run_after_commit(session)
    await run_after_commit(session)

    assert events == ["a", "b"]


async def test_nothing_registered_is_a_noop() -> None:
    """Running without callbacks does nothing."""
    await run_after_commit(_as_session(_FakeSession([])))


async def test_failing_callback_does_not_stop_the_others() -> None:
    """The commit is done, so one broken hook must not block the rest."""
    events: list[str] = []
    session = _as_session(_FakeSession(events))

    async def broken() -> None:
        raise RuntimeError("boom")

    register_after_commit(session, broken)
    register_after_commit(session, _recorder(events, "after"))

    await run_after_commit(session)

    assert events == ["after"]


async def test_api_session_runs_callbacks_after_commit() -> None:
    """The API dependency commits first and only then runs the hooks."""
    events: list[str] = []
    fake = _FakeSession(events)
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(db_session_factory=_Factory(fake)))
    )
    gen = get_db_session(cast(Any, request))

    session = await anext(gen)
    register_after_commit(cast(Any, session), _recorder(events, "hook"))
    assert events == []
    with pytest.raises(StopAsyncIteration):
        await anext(gen)

    assert events == ["commit", "hook"]


async def test_api_session_skips_callbacks_on_error() -> None:
    """A failing request neither commits nor runs the hooks."""
    events: list[str] = []
    fake = _FakeSession(events)
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(db_session_factory=_Factory(fake)))
    )
    gen = get_db_session(cast(Any, request))

    session = await anext(gen)
    register_after_commit(cast(Any, session), _recorder(events, "hook"))
    with pytest.raises(RuntimeError, match="boom"):
        await gen.athrow(RuntimeError("boom"))

    assert events == []


async def test_bot_middleware_runs_callbacks_after_commit() -> None:
    """The bot middleware runs the hooks after the update's commit."""
    events: list[str] = []
    fake = _FakeSession(events)
    factory = cast(async_sessionmaker[AsyncSession], _Factory(fake))

    async def handler(event: Any, data: dict[str, Any]) -> str:
        register_after_commit(data["session"], _recorder(events, "hook"))
        return "ok"

    result = await DbSessionMiddleware(factory)(handler, cast(Any, object()), {})

    assert result == "ok"
    assert events == ["commit", "hook"]


async def test_bot_middleware_skips_callbacks_on_error() -> None:
    """A failing handler rolls back and runs no hooks."""
    events: list[str] = []
    fake = _FakeSession(events)
    factory = cast(async_sessionmaker[AsyncSession], _Factory(fake))

    async def handler(event: Any, data: dict[str, Any]) -> str:
        register_after_commit(data["session"], _recorder(events, "hook"))
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        await DbSessionMiddleware(factory)(handler, cast(Any, object()), {})

    assert events == ["rollback"]


async def test_task_session_runs_callbacks_after_commit() -> None:
    """The task dependency commits first and only then runs the hooks."""
    events: list[str] = []
    factory = cast(async_sessionmaker[AsyncSession], _Factory(_FakeSession(events)))
    gen = get_task_session(factory)

    session = await anext(gen)
    register_after_commit(session, _recorder(events, "hook"))
    with pytest.raises(StopAsyncIteration):
        await anext(gen)

    assert events == ["commit", "hook"]

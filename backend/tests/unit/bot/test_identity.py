import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from aiogram.types import Message

from app.bot.middlewares.identity import IdentityMiddleware
from app.services.actor import Actor
from app.services.user_service import UserService


def _event(tg_id: int | None = 42) -> Any:
    event = MagicMock(spec=Message)
    event.from_user = None if tg_id is None else MagicMock(id=tg_id)
    return event


def _setup(actor: Actor | None) -> tuple[IdentityMiddleware, MagicMock, MagicMock]:
    users = MagicMock()
    users.get_actor_by_telegram_id = AsyncMock(return_value=actor)
    users.role_of = AsyncMock(return_value="child")
    container = MagicMock()
    container.build_services.return_value = {"users": users, "invites": "inv"}
    return IdentityMiddleware(container), container, users


async def test_identity_bound_user_gets_actor_and_services() -> None:
    """A bound sender gets the actor and the per-update services."""
    actor = Actor(uuid.uuid4(), uuid.uuid4(), "bot")
    middleware, container, users = _setup(actor)
    session = object()
    data: dict[str, Any] = {"session": session}
    handler = AsyncMock(return_value="ok")

    result = await middleware(handler, _event(42), data)

    assert result == "ok"
    container.build_services.assert_called_once_with(session)
    users.get_actor_by_telegram_id.assert_awaited_once_with(42)
    assert data["actor"] is actor
    assert data["role"] == "child"
    assert data["invites"] == "inv"
    handler.assert_awaited_once()


async def test_identity_unbound_or_inactive_user_gets_none() -> None:
    """Unknown and inactive senders reach the handler with actor None."""
    middleware, _, _ = _setup(None)
    data: dict[str, Any] = {"session": object()}
    handler = AsyncMock()

    await middleware(handler, _event(42), data)

    assert data["actor"] is None
    handler.assert_awaited_once()


async def test_identity_event_without_sender_has_no_actor() -> None:
    """Events without from_user are not looked up."""
    middleware, _, users = _setup(None)
    data: dict[str, Any] = {"session": object()}

    await middleware(AsyncMock(), _event(None), data)

    assert data["actor"] is None
    users.get_actor_by_telegram_id.assert_not_awaited()


async def test_get_actor_by_telegram_id_cases() -> None:
    """Active user -> bot actor; inactive or unknown -> None."""
    service = UserService(MagicMock(), MagicMock())
    active = MagicMock(id=uuid.uuid4(), family_id=uuid.uuid4(), is_active=True)
    inactive = MagicMock(is_active=False)
    service.dao = MagicMock()
    service.dao.get_by_telegram_id = AsyncMock(side_effect=[active, inactive, None])

    actor = await service.get_actor_by_telegram_id(1)

    assert actor == Actor(active.id, active.family_id, "bot")
    assert await service.get_actor_by_telegram_id(2) is None
    assert await service.get_actor_by_telegram_id(3) is None

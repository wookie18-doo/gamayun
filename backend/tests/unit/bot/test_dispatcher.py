import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Chat, Message, Update, User

from app.bot import texts
from app.bot.dispatcher import build_dispatcher
from app.bot.middlewares.db_session import DbSessionMiddleware
from app.bot.middlewares.errors import ErrorMiddleware
from app.bot.middlewares.identity import IdentityMiddleware
from app.bot.middlewares.throttling import ThrottlingMiddleware
from app.services.actor import Actor
from app.services.errors import NotFoundError

EXPECTED_ORDER = [
    ErrorMiddleware,
    DbSessionMiddleware,
    IdentityMiddleware,
    ThrottlingMiddleware,
]


class _FakeFactory:
    def __call__(self) -> _FakeFactory:
        return self

    async def __aenter__(self) -> MagicMock:
        session = MagicMock()
        session.commit = AsyncMock()
        session.rollback = AsyncMock()
        return session

    async def __aexit__(self, *exc_info: object) -> None:
        return None


@pytest.fixture(scope="module")
def container() -> MagicMock:
    """Fake composition root with mutable service mocks."""
    fake = MagicMock()
    fake.session_factory = _FakeFactory()
    fake.redis.incr_with_ttl = AsyncMock(return_value=1)
    fake.users = MagicMock()
    fake.users.role_of = AsyncMock(return_value=None)
    fake.invites = MagicMock()
    fake.links = MagicMock()
    fake.build_services.side_effect = lambda session: {
        "users": fake.users,
        "invites": fake.invites,
        "links": fake.links,
    }
    return fake


@pytest.fixture(scope="module")
def dispatcher(container: MagicMock) -> Dispatcher:
    """Build once: routers can be attached to a single dispatcher."""
    return build_dispatcher(container, "redis://unused", MemoryStorage())


def _update(text: str) -> Update:
    message = Message(
        message_id=1,
        date=datetime.now(UTC),
        chat=Chat(id=5, type="private"),
        from_user=User(id=5, is_bot=False, first_name="Маша"),
        text=text,
    )
    return Update(update_id=1, message=message)


@pytest.mark.parametrize("observer_name", ["message", "callback_query"])
def test_middlewares_registered_in_order(
    dispatcher: Dispatcher, observer_name: str
) -> None:
    """Outer middlewares are Error, DbSession, Identity, Throttling."""
    observer = getattr(dispatcher, observer_name)

    assert [type(m) for m in observer.outer_middleware] == EXPECTED_ORDER


async def test_unbound_user_is_routed_to_onboarding(
    dispatcher: Dispatcher, container: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unbound sender's chatter reaches the ask-code handler."""
    answer = AsyncMock()
    monkeypatch.setattr(Message, "answer", answer)
    container.users.get_actor_by_telegram_id = AsyncMock(return_value=None)
    bot = Bot(token="123456:TEST")  # noqa: S106

    await dispatcher.feed_update(bot, _update("привет"))

    answer.assert_awaited_once_with(text=texts.ASK_CODE)


async def test_unbound_user_code_is_redeemed(
    dispatcher: Dispatcher, container: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A typed code goes to InviteService.redeem_telegram."""
    monkeypatch.setattr(Message, "answer", AsyncMock())
    container.users.get_actor_by_telegram_id = AsyncMock(return_value=None)
    container.invites.redeem_telegram = AsyncMock(side_effect=_not_found)
    bot = Bot(token="123456:TEST")  # noqa: S106

    await dispatcher.feed_update(bot, _update("ABCD-1234"))

    container.invites.redeem_telegram.assert_awaited_once_with(5, "ABCD-1234")


async def test_bound_user_skips_onboarding(
    dispatcher: Dispatcher, container: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A bound sender never reaches onboarding handlers."""
    answer = AsyncMock()
    monkeypatch.setattr(Message, "answer", answer)
    actor = Actor(uuid.uuid4(), uuid.uuid4(), "bot")
    container.users.get_actor_by_telegram_id = AsyncMock(return_value=actor)
    container.invites.redeem_telegram = AsyncMock()
    bot = Bot(token="123456:TEST")  # noqa: S106

    await dispatcher.feed_update(bot, _update("ABCD-1234"))

    answer.assert_not_awaited()
    container.invites.redeem_telegram.assert_not_awaited()


def _not_found(*args: Any, **kwargs: Any) -> None:
    raise NotFoundError("invite")

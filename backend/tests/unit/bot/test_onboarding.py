import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from aiogram.filters import CommandObject
from aiogram.types import CallbackQuery, Message

from app.bot import texts
from app.bot.routers import onboarding
from app.services.actor import Actor
from app.services.dto.user import UserDTO
from app.services.errors import ConflictError, NotFoundError, RateLimitedError


def _message(text: str = "", tg_id: int = 5) -> Any:
    message = MagicMock(spec=Message)
    message.from_user = MagicMock(id=tg_id)
    message.text = text
    message.answer = AsyncMock()
    return message


def _user(role: str = "child") -> UserDTO:
    return UserDTO(
        id=uuid.uuid4(),
        email="a@b.c",
        username="masha",
        first_name="Маша",
        last_name="Иванова",
        family_id=uuid.uuid4(),
        role=role,
        is_active=True,
        is_verified=True,
    )


def _command(args: str) -> CommandObject:
    return CommandObject(command="start", args=args)


async def test_is_unbound_filter() -> None:
    """Only senders without an actor pass the onboarding filter."""
    bound = Actor(uuid.uuid4(), uuid.uuid4(), "bot")
    assert await onboarding.is_unbound(None) is True
    assert await onboarding.is_unbound(bound) is False


async def test_start_invite_redeems_code_and_greets() -> None:
    """Deep link code is stripped of its prefix and redeemed."""
    message = _message()
    invites = MagicMock()
    invites.redeem_telegram = AsyncMock(return_value=_user())

    await onboarding.start_invite(message, _command("inv_ABCD1234"), invites)

    invites.redeem_telegram.assert_awaited_once_with(5, "ABCD1234")
    sent = message.answer.await_args.kwargs["text"]
    assert "Маша" in sent
    assert "ребёнок" in sent


async def test_invalid_code_gets_generic_answer() -> None:
    """Any NotFoundError is reported as one generic message."""
    message = _message()
    invites = MagicMock()
    invites.redeem_telegram = AsyncMock(side_effect=NotFoundError("invite"))

    await onboarding.start_invite(message, _command("inv_BAD"), invites)

    message.answer.assert_awaited_once_with(text=texts.INVALID_CODE)


async def test_rate_limited_code_gets_rate_limit_message() -> None:
    """RateLimitedError is reported with the rate limit text."""
    message = _message("ABCD-1234")
    invites = MagicMock()
    invites.redeem_telegram = AsyncMock(side_effect=RateLimitedError())

    await onboarding.typed_code(message, invites)

    message.answer.assert_awaited_once_with(text=texts.RATE_LIMITED)


async def test_conflict_on_invite_is_reported() -> None:
    """A Telegram account bound elsewhere gets a clear message."""
    message = _message()
    invites = MagicMock()
    invites.redeem_telegram = AsyncMock(side_effect=ConflictError("x"))

    await onboarding.start_invite(message, _command("inv_ABCD1234"), invites)

    message.answer.assert_awaited_once_with(text=texts.ALREADY_BOUND)


async def test_typed_code_is_extracted_from_text() -> None:
    """A code inside a sentence is passed to the service as typed."""
    message = _message("вот мой код: abcd-1234, спасибо")
    invites = MagicMock()
    invites.redeem_telegram = AsyncMock(return_value=_user())

    await onboarding.typed_code(message, invites)

    invites.redeem_telegram.assert_awaited_once_with(5, "abcd-1234")


def test_code_pattern_ignores_ordinary_text() -> None:
    """Chatter without a code does not match, so no attempt is spent."""
    pattern = onboarding._CODE_RE
    assert pattern.search("привет, как дела") is None
    assert pattern.search("/start") is None
    assert pattern.search("ABCD-1234") is not None


async def test_start_link_binds_parent() -> None:
    """The link token is redeemed for the sender and a greeting is sent."""
    message = _message(tg_id=9)
    links = MagicMock()
    links.link_telegram_by_token = AsyncMock(return_value=_user("parent"))

    await onboarding.start_link(message, _command("link_tok-en"), links)

    links.link_telegram_by_token.assert_awaited_once_with("tok-en", 9)
    sent = message.answer.await_args.kwargs["text"]
    assert "родитель" in sent
    assert "Telegram привязан" in sent


async def test_start_link_bad_token() -> None:
    """An unknown token gets the invalid link message."""
    message = _message()
    links = MagicMock()
    links.link_telegram_by_token = AsyncMock(side_effect=NotFoundError("t"))

    await onboarding.start_link(message, _command("link_x"), links)

    message.answer.assert_awaited_once_with(text=texts.INVALID_LINK)


async def test_start_link_conflict() -> None:
    """A Telegram account bound to someone else is reported."""
    message = _message()
    links = MagicMock()
    links.link_telegram_by_token = AsyncMock(side_effect=ConflictError("x"))

    await onboarding.start_link(message, _command("link_x"), links)

    message.answer.assert_awaited_once_with(text=texts.ALREADY_BOUND)


async def test_fallback_asks_for_code() -> None:
    """Anything else from an unbound user asks for a code."""
    message = _message("привет")

    await onboarding.ask_code(message)

    message.answer.assert_awaited_once_with(text=texts.ASK_CODE)


async def test_callback_from_unbound_user_asks_for_code() -> None:
    """Button presses of unbound users get an alert asking for a code."""
    query = MagicMock(spec=CallbackQuery)
    query.answer = AsyncMock()

    await onboarding.ask_code_callback(query)

    query.answer.assert_awaited_once_with(texts.ASK_CODE, show_alert=True)

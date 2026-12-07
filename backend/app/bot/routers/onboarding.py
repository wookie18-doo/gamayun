import re

from aiogram import F, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import TelegramObject, CallbackQuery, Message

from app.bot import texts
from app.bot.presenters.common import present_bound, present_text
from app.services.actor import Actor
from app.services.errors import ConflictError, NotFoundError, RateLimitedError
from app.services.invite_service import InviteService
from app.services.telegram_link_service import TelegramLinkService

INVITE_PREFIX = "inv_"
LINK_PREFIX = "link_"
_CODE_RE = re.compile(r"\b[A-Za-z0-9]{4}-?[A-Za-z0-9]{4}\b")

router = Router(name="onboarding")


async def is_unbound(
    event: TelegramObject, actor: Actor | None = None
) -> bool:
    """
    Tell whether the sender has no bound user.

    :param event: the incoming update; aiogram passes it first to every filter.
    :param actor: actor resolved by the identity middleware.
    :return: True if the sender is not bound.
    """
    return actor is None


async def has_code(message: Message) -> bool:
    """
    Tell whether the message text contains something like an invite code.

    :param message: incoming message.
    :return: True if a code candidate is found.
    """
    return message.text is not None and _CODE_RE.search(message.text) is not None


router.message.filter(is_unbound)
router.callback_query.filter(is_unbound)


@router.message(CommandStart(deep_link=True, magic=F.args.startswith(INVITE_PREFIX)))
async def start_invite(
    message: Message, command: CommandObject, invites: InviteService
) -> None:
    """
    Redeem the invite code from ``/start inv_<code>``.

    :param message: incoming message.
    :param command: parsed command with the deep link payload.
    :param invites: invite service.
    """
    code = (command.args or "").removeprefix(INVITE_PREFIX)
    await _redeem_invite(message, invites, code)


@router.message(CommandStart(deep_link=True, magic=F.args.startswith(LINK_PREFIX)))
async def start_link(
    message: Message, command: CommandObject, links: TelegramLinkService
) -> None:
    """
    Bind the parent's Telegram by the token from ``/start link_<token>``.

    :param message: incoming message.
    :param command: parsed command with the deep link payload.
    :param links: Telegram link service.
    """
    if message.from_user is None:
        return
    token = (command.args or "").removeprefix(LINK_PREFIX)
    try:
        user = await links.link_telegram_by_token(token, message.from_user.id)
    except NotFoundError:
        await message.answer(**present_text(texts.INVALID_LINK))
    except ConflictError:
        await message.answer(**present_text(texts.ALREADY_BOUND))
    else:
        await message.answer(**present_bound(user, linked=True))


@router.message(has_code)
async def typed_code(message: Message, invites: InviteService) -> None:
    """
    Redeem an invite code typed as plain text.

    :param message: incoming message containing a code.
    :param invites: invite service.
    """
    match = _CODE_RE.search(message.text or "")
    if match is not None:
        await _redeem_invite(message, invites, match.group())


@router.message()
async def ask_code(message: Message) -> None:
    """
    Ask an unbound user for an invite code.

    :param message: any other message.
    """
    await message.answer(**present_text(texts.ASK_CODE))


@router.callback_query()
async def ask_code_callback(query: CallbackQuery) -> None:
    """
    Ask an unbound user for an invite code on a button press.

    :param query: incoming callback query.
    """
    await query.answer(texts.ASK_CODE, show_alert=True)


async def _redeem_invite(message: Message, invites: InviteService, code: str) -> None:
    if message.from_user is None:
        return
    try:
        user = await invites.redeem_telegram(message.from_user.id, code)
    except NotFoundError:
        await message.answer(**present_text(texts.INVALID_CODE))
    except RateLimitedError:
        await message.answer(**present_text(texts.RATE_LIMITED))
    except ConflictError:
        await message.answer(**present_text(texts.ALREADY_BOUND))
    else:
        await message.answer(**present_bound(user))

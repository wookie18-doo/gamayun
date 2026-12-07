from fastapi import APIRouter, Depends

from app.api.dependencies.actor import get_actor
from app.api.dependencies.invites import get_telegram_link_service
from app.api.dependencies.users import get_user_service
from app.api.v1.me.schema import MeRead, MeUpdate, TelegramLinkRead
from app.services.actor import Actor
from app.services.dto.user import ProfileDTO, ProfileUpdate
from app.services.telegram_link_service import LINK_TTL_SECONDS, TelegramLinkService
from app.services.user_service import UserService

router = APIRouter()


@router.get("/me", response_model=MeRead, tags=["me"])
async def read_me(
    actor: Actor = Depends(get_actor),
    user_service: UserService = Depends(get_user_service),
) -> ProfileDTO:
    """
    Return the current user's account.

    :param actor: who is asking.
    :param user_service: user service.
    :return: the account with personal settings.
    """
    return await user_service.get_profile(actor)


@router.patch("/me", response_model=MeRead, tags=["me"])
async def update_me(
    payload: MeUpdate,
    actor: Actor = Depends(get_actor),
    user_service: UserService = Depends(get_user_service),
) -> ProfileDTO:
    """
    Change the current user's profile and settings.

    :param payload: fields to change.
    :param actor: who is asking.
    :param user_service: user service.
    :return: the updated account.
    """
    changes = ProfileUpdate.model_validate(payload.model_dump(exclude_unset=True))
    return await user_service.update_profile(actor, changes)


@router.post("/me/telegram-link", response_model=TelegramLinkRead, tags=["me"])
async def create_telegram_link(
    actor: Actor = Depends(get_actor),
    link_service: TelegramLinkService = Depends(get_telegram_link_service),
) -> TelegramLinkRead:
    """
    Create a one-time deep link that binds a Telegram account in the bot.

    :param actor: who is asking.
    :param link_service: Telegram link service.
    :return: the deep link and its lifetime.
    """
    deep_link = await link_service.create_link(actor)
    return TelegramLinkRead(deep_link=deep_link, expires_in_seconds=LINK_TTL_SECONDS)

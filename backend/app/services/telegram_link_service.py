import secrets
import uuid
from typing import Protocol

from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.dal.user_query import UserQuery
from app.db.sql.models.users import User
from app.libs.telegram.links import build_start_link
from app.services.actor import Actor
from app.services.dto.user import UserDTO
from app.services.errors import ConflictError, NotFoundError

LINK_TTL_SECONDS = 15 * 60
_KEY_PREFIX = "tglink:"
_PAYLOAD_PREFIX = "link_"


class LinkTokenStore(Protocol):
    """Key/value storage with expiry, e.g. :class:`RedisService`."""

    async def get_value(self, key: str) -> str | None:
        """
        Read a value.

        :param key: key to read.
        :return: stored value, if any.
        """
        ...

    async def set_with_ttl(self, key: str, value: str, ttl_seconds: int) -> None:
        """
        Write a value that expires on its own.

        :param key: key to write.
        :param value: value to store.
        :param ttl_seconds: lifetime of the key.
        """
        ...

    async def delete_value(self, key: str) -> None:
        """
        Remove a key.

        :param key: key to remove.
        """
        ...


class TelegramLinkService:
    """
    Binds a Telegram account to a panel user through a one-time token.

    The panel creates a token and shows its deep link; the bot redeems the
    token it receives in ``/start link_<token>``.
    """

    def __init__(self, session: AsyncSession, store: LinkTokenStore) -> None:
        self.session = session
        self.users = UserQuery(session)
        self.store = store

    async def create_link(self, actor: Actor) -> str:
        """
        Create a one-time link token for the actor.

        :param actor: user who wants to bind Telegram.
        :raises NotFoundError: if the actor is not a user.
        :return: deep link opening the bot with the token.
        """
        if actor.user_id is None:
            raise NotFoundError("user")
        if not settings.tg_bot_username:
            raise RuntimeError("TG_BOT_USERNAME must be set to build links")
        token = secrets.token_urlsafe(24)
        await self.store.set_with_ttl(
            f"{_KEY_PREFIX}{token}", str(actor.user_id), LINK_TTL_SECONDS
        )
        return build_start_link(settings.tg_bot_username, f"{_PAYLOAD_PREFIX}{token}")

    async def link_telegram_by_token(self, token: str, tg_user_id: int) -> UserDTO:
        """
        Bind a Telegram account to the user a token was created for.

        Runs in the caller's transaction; the token is consumed on success.

        :param token: token taken from the deep link payload.
        :param tg_user_id: Telegram user id of the redeemer.
        :raises NotFoundError: if the token is unknown, expired or its user
            is gone or inactive.
        :raises ConflictError: if the account is bound to another user.
        :return: the user the account is now bound to.
        """
        key = f"{_KEY_PREFIX}{token}"
        raw_user_id = await self.store.get_value(key)
        user: User | None = None
        if raw_user_id is not None:
            user = await self.users.get_by_id(uuid.UUID(raw_user_id))
        if user is None or not user.is_active:
            raise NotFoundError("link token")
        owner = await self.users.get_by_telegram_id(tg_user_id)
        if owner is not None and owner.id != user.id:
            raise ConflictError("telegram account is already bound")
        try:
            async with self.session.begin_nested():
                await self.users.update(user.id, telegram_id=tg_user_id)
        except IntegrityError as exc:
            raise ConflictError("telegram account is already bound") from exc
        await self.store.delete_value(key)
        role = await self.users.get_role_name(user.role_id)
        return UserDTO(
            id=user.id,
            email=user.email,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
            family_id=user.family_id,
            role=role,
            is_active=user.is_active,
            is_verified=user.is_verified,
        )

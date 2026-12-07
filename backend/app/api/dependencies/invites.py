"""Dependency providers for invites, registration and Telegram linking."""

from fastapi import Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.api.dependencies.db import get_db_session
from app.api.dependencies.redis import get_redis_service
from app.api.dependencies.users import get_user_service
from app.db.sql.models.users import User
from app.services.invite_service import InviteService
from app.services.redis_service import RedisService
from app.services.telegram_link_service import TelegramLinkService
from app.services.user_service import UserService


class Registrar:
    """
    Registers a user, joining a family when an invite code is given.

    Without a code the user gets a new family. With one, the invite is
    redeemed, the user is created and the invite is consumed, all in the
    request's transaction. The invite service is only built when needed.
    """

    def __init__(
        self,
        session: AsyncSession,
        user_service: UserService,
        redis: RedisService,
    ) -> None:
        self.session = session
        self.user_service = user_service
        self.redis = redis

    async def register(
        self,
        *,
        email: str,
        password: str,
        username: str | None,
        first_name: str,
        last_name: str,
        phone: str | None,
        invite_code: str | None,
        client_ip: str,
    ) -> User:
        """
        Register a user, optionally through a parent invite.

        :param email: user email.
        :param password: plaintext password.
        :param username: user handle, generated if omitted.
        :param first_name: user first name.
        :param last_name: user last name.
        :param phone: user phone number.
        :param invite_code: parent invite code, if joining a family.
        :param client_ip: rate limit key for invite attempts.
        :raises RuntimeError: if a redeemed grant carries no invite id.
        :return: the created user.
        """
        if invite_code is None:
            return await self.user_service.register(
                email,
                password,
                username=username,
                first_name=first_name,
                last_name=last_name,
                phone=phone,
            )
        invites = InviteService(self.session, self.redis)
        grant = await invites.redeem_registration(invite_code, client_ip)
        if grant.invite_id is None:
            raise RuntimeError("invite grant without invite id")
        user = await self.user_service.register(
            email,
            password,
            username=username,
            first_name=first_name,
            last_name=last_name,
            phone=phone,
            grant=grant,
        )
        await invites.mark_used(grant.invite_id, user.id)
        return user


def get_invite_service(
    session: AsyncSession = Depends(get_db_session),
    redis: RedisService = Depends(get_redis_service),
) -> InviteService:
    """
    Build an :class:`~app.services.invite_service.InviteService`.

    :param session: asynchronous database session.
    :param redis: redis-backed attempt counter.
    :return: service instance.
    """
    return InviteService(session, redis)


def get_registrar(
    session: AsyncSession = Depends(get_db_session),
    user_service: UserService = Depends(get_user_service),
    redis: RedisService = Depends(get_redis_service),
) -> Registrar:
    """
    Build a :class:`Registrar` for the current request.

    :param session: asynchronous database session.
    :param user_service: user service.
    :param redis: redis-backed attempt counter.
    :return: registrar instance.
    """
    return Registrar(session, user_service, redis)


def get_telegram_link_service(
    session: AsyncSession = Depends(get_db_session),
    redis: RedisService = Depends(get_redis_service),
) -> TelegramLinkService:
    """
    Build a :class:`~app.services.telegram_link_service.TelegramLinkService`.

    :param session: asynchronous database session.
    :param redis: redis-backed token storage.
    :return: service instance.
    """
    return TelegramLinkService(session, redis)

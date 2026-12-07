from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from app.bot.container import BotContainer


class IdentityMiddleware(BaseMiddleware):
    """Build the services of an update and resolve who sent it."""

    def __init__(self, container: BotContainer) -> None:
        self.container = container

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        """
        Put services and the actor into the handler data.

        :param handler: next handler in the chain.
        :param event: incoming event.
        :param data: handler data; must hold the "session" key.
        :return: handler result.
        """
        data.update(self.container.build_services(data["session"]))
        sender = getattr(event, "from_user", None)
        actor = (
            await data["users"].get_actor_by_telegram_id(sender.id)
            if sender is not None
            else None
        )
        data["actor"] = actor
        data["role"] = (
            await data["users"].role_of(actor.user_id)
            if actor is not None and actor.user_id is not None
            else None
        )
        return await handler(event, data)

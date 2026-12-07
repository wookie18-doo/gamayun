from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from loguru import logger

from app.services.errors import DomainError

GENERIC_ERROR_TEXT = "Что-то пошло не так. Попробуйте позже."


class ErrorMiddleware(BaseMiddleware):
    """Turn handler errors into user-facing messages."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        """
        Run the handler and answer instead of raising.

        :param handler: next handler in the chain.
        :param event: incoming event.
        :param data: handler data.
        :return: handler result, or None when an error was handled.
        """
        try:
            return await handler(event, data)
        except DomainError as error:
            await self._answer(event, error.message or GENERIC_ERROR_TEXT)
        except Exception:
            logger.exception("Unhandled error in bot handler")
            await self._answer(event, GENERIC_ERROR_TEXT)
        return None

    @staticmethod
    async def _answer(event: TelegramObject, text: str) -> None:
        answer = getattr(event, "answer", None)
        if answer is None:
            return
        try:
            await answer(text)
        except Exception:
            logger.exception("Failed to deliver error message")

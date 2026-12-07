"""Task that delivers one Telegram message; retried when Telegram says wait."""

import asyncio

from taskiq import TaskiqDepends

from app.libs.telegram.sender import InlineButton, TelegramRateLimited, TelegramSender
from app.tasks.broker import broker
from app.tasks.dependencies import get_sender

_MAX_WAIT_S = 30.0


@broker.task(task_name="notify.send", retry_on_error=True, max_retries=5)
async def send(
    chat_id: int,
    text: str,
    buttons: list[list[dict[str, str]]] | None = None,
    sender: TelegramSender = TaskiqDepends(get_sender),
) -> None:
    """
    Send a text message with an optional inline keyboard.

    :param chat_id: Telegram chat id.
    :param text: message text.
    :param buttons: keyboard rows of ``{"text", "callback_data"|"url"}``.
    :param sender: Telegram sender.
    :raises TelegramRateLimited: after waiting, so the task is retried.
    """
    rows = (
        [
            [
                InlineButton(
                    text=item["text"],
                    callback_data=item.get("callback_data"),
                    url=item.get("url"),
                )
                for item in row
            ]
            for row in buttons
        ]
        if buttons
        else None
    )
    try:
        await sender.send_message(chat_id, text, rows)
    except TelegramRateLimited as exc:
        await asyncio.sleep(min(exc.retry_after, _MAX_WAIT_S))
        raise

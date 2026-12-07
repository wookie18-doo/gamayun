import json
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

_API = "https://api.telegram.org"
_TIMEOUT_S = 20.0
_TOO_MANY_REQUESTS = 429


class TelegramError(Exception):
    """A Telegram Bot API call failed."""


class TelegramRateLimited(TelegramError):
    """Telegram asked to slow down."""

    def __init__(self, retry_after: float) -> None:
        super().__init__(f"rate limited, retry after {retry_after}s")
        self.retry_after = retry_after


@dataclass(frozen=True)
class InlineButton:
    """One inline keyboard button: a callback or a link."""

    text: str
    callback_data: str | None = None
    url: str | None = None


class TelegramSender(Protocol):
    """Sends messages through the Bot API and downloads files from it."""

    async def send_message(
        self,
        chat_id: int,
        text: str,
        buttons: list[list[InlineButton]] | None = None,
    ) -> None:
        """
        Send a text message.

        :param chat_id: Telegram chat id.
        :param text: message text.
        :param buttons: inline keyboard rows.
        :raises TelegramRateLimited: if Telegram answers 429.
        :raises TelegramError: on any other API failure.
        """
        ...

    async def send_photo(
        self,
        chat_id: int,
        photo: bytes,
        caption: str | None = None,
        buttons: list[list[InlineButton]] | None = None,
    ) -> None:
        """
        Send a photo with a caption.

        :param chat_id: Telegram chat id.
        :param photo: image bytes.
        :param caption: optional caption.
        :param buttons: inline keyboard rows.
        :raises TelegramRateLimited: if Telegram answers 429.
        :raises TelegramError: on any other API failure.
        """
        ...

    async def download_file(self, file_id: str) -> bytes:
        """
        Download a file a user sent to the bot.

        :param file_id: Telegram file id.
        :raises TelegramError: if the file cannot be fetched.
        :return: file content.
        """
        ...


class BotApiSender:
    """TelegramSender over plain HTTPS calls to the Bot API."""

    def __init__(
        self, token: str, client: httpx.AsyncClient | None = None, api: str = _API
    ) -> None:
        self._token = token
        self._api = api
        self._client = client or httpx.AsyncClient(timeout=_TIMEOUT_S)

    async def send_message(
        self,
        chat_id: int,
        text: str,
        buttons: list[list[InlineButton]] | None = None,
    ) -> None:
        """
        Send a text message.

        :param chat_id: Telegram chat id.
        :param text: message text.
        :param buttons: inline keyboard rows.
        """
        payload: dict[str, Any] = {"chat_id": chat_id, "text": text}
        if buttons:
            payload["reply_markup"] = {"inline_keyboard": _keyboard(buttons)}
        await self._call("sendMessage", json=payload)

    async def send_photo(
        self,
        chat_id: int,
        photo: bytes,
        caption: str | None = None,
        buttons: list[list[InlineButton]] | None = None,
    ) -> None:
        """
        Send a photo with a caption.

        :param chat_id: Telegram chat id.
        :param photo: image bytes.
        :param caption: optional caption.
        :param buttons: inline keyboard rows.
        """
        data: dict[str, Any] = {"chat_id": str(chat_id)}
        if caption:
            data["caption"] = caption
        if buttons:
            data["reply_markup"] = json.dumps({"inline_keyboard": _keyboard(buttons)})
        await self._call(
            "sendPhoto", data=data, files={"photo": ("photo.jpg", photo)}
        )

    async def download_file(self, file_id: str) -> bytes:
        """
        Download a file a user sent to the bot.

        :param file_id: Telegram file id.
        :raises TelegramError: if the file cannot be fetched.
        :return: file content.
        """
        info = await self._call("getFile", json={"file_id": file_id})
        path = info.get("file_path")
        if not path:
            raise TelegramError("Telegram returned no file path")
        try:
            response = await self._client.get(
                f"{self._api}/file/bot{self._token}/{path}"
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise TelegramError("cannot download the file") from exc
        return response.content

    async def _call(self, method: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = await self._client.post(
                f"{self._api}/bot{self._token}/{method}", **kwargs
            )
        except httpx.HTTPError as exc:
            raise TelegramError(f"{method} failed: {type(exc).__name__}") from exc
        body = _json(response)
        if response.status_code == _TOO_MANY_REQUESTS:
            retry = body.get("parameters", {}).get("retry_after", 1)
            raise TelegramRateLimited(float(retry))
        if response.status_code >= httpx.codes.BAD_REQUEST or not body.get("ok"):
            raise TelegramError(
                f"{method} failed: {body.get('description', response.status_code)}"
            )
        result = body.get("result")
        return result if isinstance(result, dict) else {}

    async def aclose(self) -> None:
        """Close the HTTP client."""
        await self._client.aclose()


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _keyboard(buttons: list[list[InlineButton]]) -> list[list[dict[str, str]]]:
    rows: list[list[dict[str, str]]] = []
    for row in buttons:
        rows.append(
            [
                {"text": item.text, "url": item.url}
                if item.url
                else {"text": item.text, "callback_data": item.callback_data or ""}
                for item in row
            ]
        )
    return rows

import json

import httpx
import pytest

from app.libs.telegram.sender import (
    BotApiSender,
    InlineButton,
    TelegramError,
    TelegramRateLimited,
)

TOKEN = "123456:TEST"


def _sender(handler: httpx.MockTransport) -> BotApiSender:
    return BotApiSender(TOKEN, httpx.AsyncClient(transport=handler))


async def test_send_message_builds_the_keyboard() -> None:
    """Buttons become an inline keyboard of links and callbacks."""
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"ok": True, "result": {}})

    await _sender(httpx.MockTransport(handler)).send_message(
        7,
        "hi",
        [[InlineButton("Open", url="https://x"), InlineButton("Ok", callback_data="a:b")]],
    )
    assert seen["url"] == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    assert seen["body"] == {
        "chat_id": 7,
        "text": "hi",
        "reply_markup": {
            "inline_keyboard": [
                [{"text": "Open", "url": "https://x"}, {"text": "Ok", "callback_data": "a:b"}]
            ]
        },
    }


async def test_rate_limit_carries_retry_after() -> None:
    """A 429 becomes TelegramRateLimited with the wait Telegram asked for."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429, json={"ok": False, "parameters": {"retry_after": 3}}
        )

    with pytest.raises(TelegramRateLimited) as info:
        await _sender(httpx.MockTransport(handler)).send_message(7, "hi")
    assert info.value.retry_after == 3.0


async def test_api_and_network_errors_are_mapped() -> None:
    """Other failures raise TelegramError with the description."""

    def refuse(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400, json={"ok": False, "description": "chat not found"}
        )

    with pytest.raises(TelegramError, match="chat not found"):
        await _sender(httpx.MockTransport(refuse)).send_message(7, "hi")

    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    with pytest.raises(TelegramError, match="ConnectError"):
        await _sender(httpx.MockTransport(broken)).send_message(7, "hi")


async def test_send_photo_posts_multipart() -> None:
    """A photo goes out as multipart with the caption."""
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["type"] = request.headers["content-type"]
        seen["body"] = request.content
        return httpx.Response(200, json={"ok": True, "result": {}})

    await _sender(httpx.MockTransport(handler)).send_photo(7, b"PNG", "cap")
    assert str(seen["type"]).startswith("multipart/form-data")
    assert b"cap" in seen["body"]  # type: ignore[operator]
    assert b"PNG" in seen["body"]  # type: ignore[operator]


async def test_download_file_fetches_by_path() -> None:
    """A file id is resolved to a path and then downloaded."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/getFile"):
            return httpx.Response(
                200, json={"ok": True, "result": {"file_path": "photos/a.jpg"}}
            )
        assert request.url.path == f"/file/bot{TOKEN}/photos/a.jpg"
        return httpx.Response(200, content=b"bytes")

    assert await _sender(httpx.MockTransport(handler)).download_file("f1") == b"bytes"

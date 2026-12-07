from collections.abc import AsyncGenerator

import pytest
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiohttp.test_utils import TestClient, TestServer

from app.bot.__main__ import build_web_app
from app.config.settings import Settings

SECRET = "s3cret"  # noqa: S105
HEADER = "X-Telegram-Bot-Api-Secret-Token"


@pytest.fixture
async def webhook_client() -> AsyncGenerator[TestClient, None]:
    """Serve the webhook app without any external services."""
    cfg = Settings(tg_webhook_path="path", tg_webhook_secret=SECRET)
    bot = Bot(token="123456:TEST")  # noqa: S106
    dispatcher = Dispatcher(storage=MemoryStorage())
    client = TestClient(TestServer(build_web_app(bot, dispatcher, cfg)))
    await client.start_server()
    try:
        yield client
    finally:
        await client.close()


async def test_webhook_rejects_missing_secret(webhook_client: TestClient) -> None:
    """A request without the secret header is rejected."""
    resp = await webhook_client.post("/tg/path", json={"update_id": 1})
    assert resp.status == 401


async def test_webhook_rejects_wrong_secret(webhook_client: TestClient) -> None:
    """A request with a wrong secret is rejected."""
    resp = await webhook_client.post(
        "/tg/path",
        json={"update_id": 1},
        headers={HEADER: "nope"},
    )
    assert resp.status == 401


async def test_webhook_accepts_valid_secret(webhook_client: TestClient) -> None:
    """A request with the right secret is accepted."""
    resp = await webhook_client.post(
        "/tg/path",
        json={"update_id": 1},
        headers={HEADER: SECRET},
    )
    assert resp.status == 200

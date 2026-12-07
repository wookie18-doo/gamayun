from collections.abc import Iterator

import pytest
from fastapi import FastAPI

from app.api.dependencies.content import get_storage, get_subject_registry
from app.api.dependencies.redis import get_redis_service
from app.config.settings import settings
from app.services.subjects.math import MathModule
from app.services.subjects.registry import SubjectRegistry
from tests.fakes import FakeRedisService, FakeStorage

BOT_USERNAME = "gamayun_test_bot"
BOT_TOKEN = "123456:API-test-token"  # noqa: S105


@pytest.fixture
def api_env(
    fastapi_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> Iterator[FakeRedisService]:
    """
    Configure settings and an in-memory Redis for API tests.

    :param fastapi_app: the application.
    :param monkeypatch: pytest monkeypatch.
    :yield: the fake Redis the app uses.
    """
    monkeypatch.setattr(settings, "users_secret", "u" * 64)
    monkeypatch.setattr(settings, "invite_secret", "test-invite-secret")
    monkeypatch.setattr(settings, "invite_max_attempts_per_hour", 5)
    monkeypatch.setattr(settings, "tg_bot_username", BOT_USERNAME)
    monkeypatch.setattr(settings, "tg_bot_token", BOT_TOKEN)
    fake = FakeRedisService()
    fastapi_app.dependency_overrides[get_redis_service] = lambda: fake
    yield fake
    fastapi_app.dependency_overrides.pop(get_redis_service, None)


@pytest.fixture
def content_env(
    fastapi_app: FastAPI, api_env: FakeRedisService
) -> Iterator[FakeStorage]:
    """
    Give the content API an in-memory storage and a math-only registry.

    :param fastapi_app: the application.
    :param api_env: settings and Redis fake the API tests need.
    :yield: the fake storage the app uses.
    """
    storage = FakeStorage()
    registry = SubjectRegistry()
    registry.register(MathModule())
    fastapi_app.dependency_overrides[get_storage] = lambda: storage
    fastapi_app.dependency_overrides[get_subject_registry] = lambda: registry
    yield storage
    fastapi_app.dependency_overrides.pop(get_storage, None)
    fastapi_app.dependency_overrides.pop(get_subject_registry, None)

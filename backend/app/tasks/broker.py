from typing import Any

import taskiq_fastapi
from taskiq import (
    AsyncBroker,
    AsyncResultBackend,
    InMemoryBroker,
    SmartRetryMiddleware,
)
from taskiq_redis import ListQueueBroker, RedisAsyncResultBackend

from app.config.settings import settings

result_backend: AsyncResultBackend[Any] = RedisAsyncResultBackend(
    redis_url=str(settings.redis_url.with_path("/1")),
)
broker: AsyncBroker = (
    ListQueueBroker(
        str(settings.redis_url.with_path("/1")),
        # redis-py 8 defaults to 5s; idle BRPOP would crash the worker
        socket_timeout=None,
    )
    .with_result_backend(result_backend)
    .with_middlewares(
        SmartRetryMiddleware(
            default_retry_count=3,
            default_delay=10,
            use_jitter=True,
            use_delay_exponent=True,
            max_delay_exponent=300,
        )
    )
)

if settings.environment.lower() == "pytest":
    broker = InMemoryBroker()

taskiq_fastapi.init(
    broker,
    "app.main:app",
)

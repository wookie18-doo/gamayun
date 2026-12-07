from collections.abc import AsyncGenerator
from contextlib import AsyncExitStack, asynccontextmanager
from functools import partial

from fastapi import FastAPI
from loguru import logger
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.db.sql.db import create_db_engine, create_session_factory
from app.libs.embeddings.factory import build_embedder
from app.libs.jobs.dispatcher import TaskiqJobDispatcher
from app.libs.llm.factory import build_llm
from app.libs.redis.client import RedisClient
from app.libs.storage.factory import build_storage
from app.libs.storage.protocol import Storage
from app.services.language.lexicons import LexiconRegistry
from app.services.retelling.store import EmbeddingStore
from app.services.llm_usage import record_usage
from app.services.redis_service import RedisService
from app.services.subjects.registry import (
    SubjectDeps,
    SubjectRegistry,
    build_default_registry,
)
from app.services.subjects.startup import validate_subject_handlers
from app.tasks import (  # noqa: F401  # registers task names
    checking,
    content,
    maintenance,
    notify,
    planning,
)
from app.tasks.broker import broker


@asynccontextmanager
async def lifespan_setup(
    app: FastAPI,
) -> AsyncGenerator[None, None]:  # pragma: no cover
    """
    Actions to run on application startup.

    This function uses fastAPI app to store data
    in the state, such as db_engine.

    :param app: the fastAPI application.
    :return: function that actually performs actions.
    """

    async with AsyncExitStack() as stack:
        app.middleware_stack = None
        if not broker.is_worker_process:
            await broker.startup()
            stack.push_async_callback(broker.shutdown)
        app.state.db_engine = create_db_engine()
        stack.push_async_callback(app.state.db_engine.dispose)
        app.state.db_session_factory = create_session_factory(app.state.db_engine)
        app.state.redis_client = RedisClient(str(settings.redis_url))
        await app.state.redis_client.connect()
        stack.push_async_callback(app.state.redis_client.disconnect)
        app.state.redis_service = RedisService(app.state.redis_client)
        app.state.job_dispatcher = TaskiqJobDispatcher(broker)
        app.state.storage = build_storage(settings)
        stack.push_async_callback(_close_storage, app.state.storage)
        if settings.storage_backend == "local" and not settings.storage_sign_secret:
            logger.warning("STORAGE_SIGN_SECRET is empty: file links will fail")
        app.state.llm = build_llm(
            settings, on_usage=partial(record_usage, app.state.db_session_factory)
        )
        stack.push_async_callback(app.state.llm.aclose)
        app.state.embedder = build_embedder(settings)
        stack.push_async_callback(app.state.embedder.aclose)
        app.state.subject_registry = build_default_registry(
            SubjectDeps(
                llm=app.state.llm,
                embedder=app.state.embedder,
                lexicons=LexiconRegistry(app.state.db_session_factory),
                embeddings=EmbeddingStore(app.state.db_session_factory),
            )
        )
        async with app.state.db_session_factory() as session:
            await _validate_subjects(session, app.state.subject_registry)
        app.middleware_stack = app.build_middleware_stack()

        yield


async def _validate_subjects(
    session: AsyncSession, registry: SubjectRegistry
) -> None:  # pragma: no cover
    """
    Check the DB catalog against the registered subject modules.

    Subjects with a module must cover all their task types; subjects without
    a module yet only log a warning until stage 4 makes them strict.

    :param session: DB session.
    :param registry: subject registry.
    """
    await validate_subject_handlers(session, registry, registry.codes())


async def _close_storage(storage: Storage) -> None:  # pragma: no cover
    """
    Close the storage if its backend holds resources.

    :param storage: storage built at startup.
    """
    close = getattr(storage, "aclose", None)
    if close is not None:
        await close()

import importlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.db.sql.db import create_db_engine, create_session_factory
from app.libs.jobs.dispatcher import JobDispatcher, TaskiqJobDispatcher
from app.libs.llm.factory import build_llm
from app.libs.redis.client import RedisClient
from app.libs.storage.factory import build_storage
from app.libs.storage.protocol import Storage
from app.services.checking.review_service import ReviewService
from app.services.checking.submission_service import SubmissionService
from app.services.email_sender import NoopEmailSender
from app.services.invite_service import InviteService
from app.services.language.lexicons import LexiconRegistry
from app.services.media_service import MediaService
from app.services.notification_service import NotificationService
from app.services.planning.child_view_service import ChildViewService
from app.services.redis_service import RedisService
from app.services.telegram_link_service import TelegramLinkService
from app.services.subjects.registry import (
    SubjectDeps,
    SubjectRegistry,
    build_default_registry,
)
from app.services.user_service import UserService
from app.tasks.broker import broker

# imported by name: the bot only needs the task names known to the broker
TASK_MODULES = (
    "app.tasks.checking",
    "app.tasks.content",
    "app.tasks.maintenance",
    "app.tasks.notify",
    "app.tasks.planning",
)


@dataclass
class BotContainer:
    """Long-lived resources of the bot process."""

    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    redis_client: RedisClient
    redis: RedisService
    storage: Storage
    registry: SubjectRegistry
    jobs: JobDispatcher
    closers: list[Callable[[], Awaitable[None]]] = field(default_factory=list)

    async def start(self) -> None:
        """Open the Redis connection pool and the job broker."""
        await self.redis_client.connect()
        await broker.startup()

    async def close(self) -> None:
        """Release held resources."""
        for closer in self.closers:
            await closer()
        await broker.shutdown()
        await self.redis_client.disconnect()
        await self.engine.dispose()

    def build_services(self, session: AsyncSession) -> dict[str, Any]:
        """
        Build the services of one update on top of its session.

        :param session: database session of the update.
        :return: services keyed by the handler argument names.
        """
        return {
            "users": UserService(session, NoopEmailSender()),
            "invites": LazyService(lambda: InviteService(session, self.redis)),
            "links": LazyService(lambda: TelegramLinkService(session, self.redis)),
            "child_view": ChildViewService(session, self.registry),
            "submissions": SubmissionService(session, self.jobs),
            "media": MediaService(session, self.storage),
            "reviews": ReviewService(
                session, notifier=NotificationService(session, self.jobs)
            ),
            "redis": self.redis,
        }


def build_container() -> BotContainer:
    """
    Create the engine, session factory and Redis client.

    Call :meth:`BotContainer.start` before using the container.

    :return: container with shared resources.
    """
    engine = create_db_engine()
    redis_client = RedisClient(str(settings.redis_url))
    llm = build_llm(settings)
    for name in TASK_MODULES:
        importlib.import_module(name)
    session_factory = create_session_factory(engine)
    return BotContainer(
        engine=engine,
        session_factory=session_factory,
        redis_client=redis_client,
        redis=RedisService(redis_client),
        storage=build_storage(settings),
        registry=build_default_registry(
            SubjectDeps(llm=llm, lexicons=LexiconRegistry(session_factory))
        ),
        jobs=TaskiqJobDispatcher(broker),
        closers=[llm.aclose],
    )


class LazyService:
    """
    Builds the wrapped service on first use.

    Keeps a service whose constructor needs optional settings, such as
    ``INVITE_SECRET``, from failing updates that never touch it.
    """

    def __init__(self, factory: Callable[[], Any]) -> None:
        self._factory = factory
        self._service: Any = None

    def __getattr__(self, name: str) -> Any:
        """
        Delegate an attribute to the service, building it if needed.

        :param name: attribute name.
        :return: attribute of the wrapped service.
        """
        if self._service is None:
            self._service = self._factory()
        return getattr(self._service, name)

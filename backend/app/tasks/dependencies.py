"""Composition root of background tasks; the only place tasks see libs."""

from collections.abc import AsyncGenerator
from functools import lru_cache, partial

from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession
from taskiq import TaskiqDepends

from app.config.settings import settings
from app.db.sql.db import create_db_engine, create_session_factory
from app.libs.documents.pdf import PdfiumRenderer
from app.libs.documents.protocol import PdfRenderer
from app.libs.imaging.copybook import PillowSampleRenderer
from app.libs.jobs.dispatcher import JobDispatcher, TaskiqJobDispatcher
from app.libs.llm.factory import build_llm
from app.libs.embeddings.factory import build_embedder
from app.libs.embeddings.protocol import Embedder
from app.libs.llm.protocol import LLMClient
from app.libs.stt.factory import build_stt
from app.libs.stt.protocol import SpeechToText
from app.libs.storage.factory import build_storage
from app.libs.telegram.sender import BotApiSender, TelegramSender
from app.libs.translation.factory import build_translator
from app.libs.storage.protocol import Storage
from app.services.actor import Actor
from app.services.after_commit import run_after_commit
from app.services.checking.check_service import CheckService
from app.services.content.book_translation_service import BookTranslationService
from app.services.content.exercise_service import ExerciseService
from app.services.content.generation_service import GenerationService
from app.services.content.import_service import ImportService
from app.services.content.translation_service import TranslationService
from app.services.language.lexicons import LexiconRegistry
from app.services.llm_usage import record_usage
from app.services.maintenance_service import MaintenanceService
from app.services.notification_service import NotificationService
from app.services.planning.tick_service import TickService
from app.services.retelling.service import RetellingService
from app.services.retelling.store import EmbeddingStore
from app.services.planning.week_service import WeekService
from app.services.subjects.media import MediaMaker
from app.services.subjects.registry import (
    SubjectDeps,
    SubjectRegistry,
    build_default_registry,
)
from app.tasks.broker import broker


@lru_cache(maxsize=1)
def _session_factory() -> async_sessionmaker[AsyncSession]:
    return create_session_factory(create_db_engine())


@lru_cache(maxsize=1)
def _storage() -> Storage:
    return build_storage(settings)


@lru_cache(maxsize=1)
def _embedder() -> Embedder:
    return build_embedder(settings)


@lru_cache(maxsize=1)
def _stt() -> SpeechToText | None:
    return build_stt(settings) if settings.groq_api_key else None


@lru_cache(maxsize=1)
def _llm() -> LLMClient:
    return build_llm(settings, on_usage=partial(record_usage, _session_factory()))


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """
    Provide the process-wide session factory.

    :return: session factory bound to the worker's engine.
    """
    return _session_factory()


async def get_task_session(
    factory: async_sessionmaker[AsyncSession] = TaskiqDepends(get_session_factory),
) -> AsyncGenerator[AsyncSession, None]:
    """
    Open the session of one task run, commit it and run after-commit hooks.

    A failing task raises inside the ``yield``, so nothing is committed and
    the session is rolled back on close.

    :param factory: session factory.
    :yield: database session shared by all dependencies of the task.
    """
    async with factory() as session:
        yield session
        await session.commit()
        await run_after_commit(session)


def get_system_actor() -> Actor:
    """
    Provide the actor background tasks act as.

    :return: the system actor.
    """
    return Actor.system()


def get_storage() -> Storage:
    """
    Provide the file storage.

    :return: storage chosen in settings.
    """
    return _storage()


def get_llm() -> LLMClient:
    """
    Provide the LLM client.

    :return: shared LLM client.
    """
    return _llm()


def get_pdf_renderer() -> PdfRenderer:
    """
    Provide the PDF renderer.

    :return: PDFium based renderer.
    """
    return PdfiumRenderer()


def get_job_dispatcher() -> JobDispatcher:
    """
    Provide the dispatcher that enqueues jobs by name.

    :return: Taskiq based dispatcher.
    """
    return TaskiqJobDispatcher(broker)


def get_import_service(
    session: AsyncSession = TaskiqDepends(get_task_session),
    storage: Storage = TaskiqDepends(get_storage),
    llm: LLMClient = TaskiqDepends(get_llm),
    renderer: PdfRenderer = TaskiqDepends(get_pdf_renderer),
    jobs: JobDispatcher = TaskiqDepends(get_job_dispatcher),
) -> ImportService:
    """
    Build the service behind the import tasks.

    :param session: task session.
    :param storage: file storage.
    :param llm: LLM client.
    :param renderer: PDF renderer.
    :param jobs: job dispatcher.
    :return: import service.
    """
    return ImportService(session, storage, llm, renderer=renderer, jobs=jobs)


def get_subject_registry(llm: LLMClient = TaskiqDepends(get_llm)) -> SubjectRegistry:
    """
    Build the registry of subject modules.

    :param llm: LLM client for the modules that need one.
    :return: registry with every implemented subject.
    """
    return build_default_registry(
        SubjectDeps(
            llm=llm,
            embedder=_embedder(),
            lexicons=LexiconRegistry(_session_factory()),
            embeddings=EmbeddingStore(_session_factory()),
        )
    )


def get_notification_service(
    session: AsyncSession = TaskiqDepends(get_task_session),
    jobs: JobDispatcher = TaskiqDepends(get_job_dispatcher),
) -> NotificationService:
    """
    Build the service that composes and queues messages.

    :param session: task session.
    :param jobs: job dispatcher.
    :return: notification service.
    """
    return NotificationService(session, jobs)


def get_check_service(
    session: AsyncSession = TaskiqDepends(get_task_session),
    storage: Storage = TaskiqDepends(get_storage),
    llm: LLMClient = TaskiqDepends(get_llm),
    registry: SubjectRegistry = TaskiqDepends(get_subject_registry),
    notifier: NotificationService = TaskiqDepends(get_notification_service),
) -> CheckService:
    """
    Build the service behind the checking task.

    :param session: task session.
    :param storage: file storage.
    :param llm: LLM client.
    :param registry: subject modules.
    :param notifier: notification service for review messages.
    :return: check service.
    """
    return CheckService(
        session, storage, llm, registry, transcriber=_stt(), notifier=notifier
    )


@lru_cache(maxsize=1)
def _sender() -> TelegramSender:
    return BotApiSender(settings.tg_bot_token)


def get_sender() -> TelegramSender:
    """
    Provide the Telegram sender.

    :return: Bot API sender with the configured token.
    """
    return _sender()


def get_generation_service(
    session: AsyncSession = TaskiqDepends(get_task_session),
    storage: Storage = TaskiqDepends(get_storage),
    registry: SubjectRegistry = TaskiqDepends(get_subject_registry),
    jobs: JobDispatcher = TaskiqDepends(get_job_dispatcher),
) -> GenerationService:
    """
    Build the generator the planning tick uses for unfilled places.

    :param session: task session.
    :param storage: file storage.
    :param registry: subject modules.
    :param jobs: job dispatcher.
    :return: generation service.
    """
    media = MediaMaker(storage, PillowSampleRenderer(settings.copybook_font_path))
    return GenerationService(session, registry, media, jobs)


def get_week_service(
    session: AsyncSession = TaskiqDepends(get_task_session),
    storage: Storage = TaskiqDepends(get_storage),
    registry: SubjectRegistry = TaskiqDepends(get_subject_registry),
    notifier: NotificationService = TaskiqDepends(get_notification_service),
    generation: GenerationService = TaskiqDepends(get_generation_service),
    jobs: JobDispatcher = TaskiqDepends(get_job_dispatcher),
) -> WeekService:
    """
    Build the week service used by the planning tick.

    :param session: task session.
    :param storage: file storage.
    :param registry: subject modules.
    :param notifier: notification service.
    :param generation: generator of new exercises for unfilled places.
    :param jobs: job dispatcher.
    :return: week service.
    """
    translator = (
        TranslationService(
            session, build_translator(settings), storage, registry, settings
        )
        if settings.deepl_api_key
        else None
    )
    return WeekService(
        session,
        exercises=ExerciseService(session, storage, registry, jobs),
        translator=translator,
        generator=generation,
        notifier=notifier,
    )


def get_tick_service(
    session: AsyncSession = TaskiqDepends(get_task_session),
    weeks: WeekService = TaskiqDepends(get_week_service),
    notifier: NotificationService = TaskiqDepends(get_notification_service),
) -> TickService:
    """
    Build the service behind ``planning.tick``.

    :param session: task session.
    :param weeks: week service.
    :param notifier: notification service, also sends the reminders.
    :return: tick service.
    """
    return TickService(session, weeks, reminder=notifier)


def get_maintenance_service(
    session: AsyncSession = TaskiqDepends(get_task_session),
    storage: Storage = TaskiqDepends(get_storage),
    jobs: JobDispatcher = TaskiqDepends(get_job_dispatcher),
) -> MaintenanceService:
    """
    Build the service behind the maintenance tasks.

    :param session: task session.
    :param storage: file storage.
    :param jobs: job dispatcher.
    :return: maintenance service.
    """
    return MaintenanceService(session, storage, jobs)


def get_retelling_service(
    session: AsyncSession = TaskiqDepends(get_task_session),
    jobs: JobDispatcher = TaskiqDepends(get_job_dispatcher),
) -> RetellingService:
    """
    Build the service behind the embedding tasks.

    :param session: task session.
    :param jobs: job dispatcher.
    :return: retelling service.
    """
    return RetellingService(session, _embedder(), jobs)


def get_book_translation_service(
    session: AsyncSession = TaskiqDepends(get_task_session),
    storage: Storage = TaskiqDepends(get_storage),
    registry: SubjectRegistry = TaskiqDepends(get_subject_registry),
) -> BookTranslationService:
    """
    Build the service behind the book translation task.

    :param session: task session.
    :param storage: file storage.
    :param registry: subject modules.
    :return: book translation service.
    """
    translation = TranslationService(
        session, build_translator(settings), storage, registry, settings
    )
    return BookTranslationService(session, translation, storage)


def get_translation_service(
    session: AsyncSession = TaskiqDepends(get_task_session),
    storage: Storage = TaskiqDepends(get_storage),
    registry: SubjectRegistry = TaskiqDepends(get_subject_registry),
) -> TranslationService:
    """
    Build the service behind the exercise translation task.

    :param session: task session.
    :param storage: file storage.
    :param registry: subject modules.
    :return: translation service.
    """
    return TranslationService(
        session, build_translator(settings), storage, registry, settings
    )


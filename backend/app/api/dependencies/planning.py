"""Dependency providers for plans, weeks, submissions and review."""

from fastapi import Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.api.dependencies.content import get_llm, get_storage, get_subject_registry
from app.api.dependencies.db import get_db_session
from app.api.dependencies.jobs import get_job_dispatcher
from app.config.settings import settings
from app.libs.imaging.copybook import PillowSampleRenderer
from app.libs.jobs.dispatcher import JobDispatcher
from app.libs.llm.protocol import LLMClient
from app.libs.storage.protocol import Storage
from app.libs.translation.factory import build_translator
from app.services.checking.review_service import ReviewService
from app.services.checking.submission_service import SubmissionService
from app.services.content.exercise_service import ExerciseService
from app.services.content.generation_service import GenerationService
from app.services.content.translation_service import TranslationService
from app.services.notification_service import NotificationService
from app.services.planning.plan_service import PlanService
from app.services.planning.week_service import WeekService
from app.services.progress_service import ProgressService
from app.services.subjects.media import MediaMaker
from app.services.subjects.registry import SubjectRegistry


def get_notification_service(
    session: AsyncSession = Depends(get_db_session),
    jobs: JobDispatcher = Depends(get_job_dispatcher),
) -> NotificationService:
    """
    Build the service that composes and queues messages.

    :param session: asynchronous database session.
    :param jobs: job dispatcher.
    :return: service instance.
    """
    return NotificationService(session, jobs)


def get_plan_service(session: AsyncSession = Depends(get_db_session)) -> PlanService:
    """
    Build a :class:`~app.services.planning.plan_service.PlanService`.

    :param session: asynchronous database session.
    :return: service instance.
    """
    return PlanService(session)


def get_generation_service(
    session: AsyncSession = Depends(get_db_session),
    storage: Storage = Depends(get_storage),
    registry: SubjectRegistry = Depends(get_subject_registry),
    jobs: JobDispatcher = Depends(get_job_dispatcher),
    llm: LLMClient = Depends(get_llm),
) -> GenerationService:
    """
    Build a :class:`~app.services.content.generation_service.GenerationService`.

    :param session: asynchronous database session.
    :param storage: file storage.
    :param registry: subject modules.
    :param jobs: job dispatcher.
    :param llm: LLM client.
    :return: service instance.
    """
    media = MediaMaker(storage, PillowSampleRenderer(settings.copybook_font_path))
    return GenerationService(session, registry, media, jobs, llm=llm)


def get_progress_service(
    session: AsyncSession = Depends(get_db_session),
) -> ProgressService:
    """
    Build a :class:`~app.services.progress_service.ProgressService`.

    :param session: asynchronous database session.
    :return: service instance.
    """
    return ProgressService(session)


def get_week_service(
    session: AsyncSession = Depends(get_db_session),
    storage: Storage = Depends(get_storage),
    registry: SubjectRegistry = Depends(get_subject_registry),
    notifier: NotificationService = Depends(get_notification_service),
    generation: GenerationService = Depends(get_generation_service),
    jobs: JobDispatcher = Depends(get_job_dispatcher),
) -> WeekService:
    """
    Build a :class:`~app.services.planning.week_service.WeekService`.

    Translation is wired only when a DeepL key is configured.

    :param session: asynchronous database session.
    :param storage: file storage.
    :param registry: subject modules.
    :param notifier: notification service.
    :param generation: generator of new exercises for unfilled places.
    :param jobs: job dispatcher.
    :return: service instance.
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


def get_review_service(
    session: AsyncSession = Depends(get_db_session),
    notifier: NotificationService = Depends(get_notification_service),
) -> ReviewService:
    """
    Build a :class:`~app.services.checking.review_service.ReviewService`.

    :param session: asynchronous database session.
    :param notifier: notification service.
    :return: service instance.
    """
    return ReviewService(session, notifier=notifier)


def get_submission_service(
    session: AsyncSession = Depends(get_db_session),
    jobs: JobDispatcher = Depends(get_job_dispatcher),
) -> SubmissionService:
    """
    Build a :class:`~app.services.checking.submission_service.SubmissionService`.

    :param session: asynchronous database session.
    :param jobs: job dispatcher.
    :return: service instance.
    """
    return SubmissionService(session, jobs)

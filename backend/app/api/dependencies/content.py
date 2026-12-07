"""Dependency providers for books, exercises and file links."""

from fastapi import Depends
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette.requests import Request

from app.api.dependencies.db import get_db_session
from app.api.dependencies.jobs import get_job_dispatcher
from app.config.settings import settings
from app.libs.jobs.dispatcher import JobDispatcher
from app.libs.llm.protocol import LLMClient
from app.libs.storage.protocol import Storage
from app.libs.translation.errors import TranslationError
from app.libs.translation.factory import build_translator
from app.services.content.book_service import BookService
from app.services.content.drawing_service import DrawingService
from app.services.content.exercise_service import ExerciseService
from app.services.content.translation_service import TranslationService
from app.services.file_links import FileLinks
from app.services.errors import ServiceUnavailableError
from app.services.file_service import FileService
from app.services.subjects.registry import SubjectRegistry

FILES_PATH = "/api/v1/files"


def get_storage(request: Request) -> Storage:
    """
    Return the storage built at startup.

    :param request: current request.
    :return: storage shared across requests.
    """
    return request.app.state.storage


def get_subject_registry(request: Request) -> SubjectRegistry:
    """
    Return the subject registry built at startup.

    :param request: current request.
    :return: registry shared across requests.
    """
    return request.app.state.subject_registry


def get_file_links(storage: Storage = Depends(get_storage)) -> FileLinks:
    """
    Build the helper that turns storage keys into signed links.

    :param storage: file storage.
    :return: link builder.
    """
    return FileLinks(storage, FILES_PATH, settings.file_link_ttl_s)


def get_book_service(
    session: AsyncSession = Depends(get_db_session),
    storage: Storage = Depends(get_storage),
    jobs: JobDispatcher = Depends(get_job_dispatcher),
) -> BookService:
    """
    Build a :class:`~app.services.content.book_service.BookService`.

    :param session: asynchronous database session.
    :param storage: file storage.
    :param jobs: job dispatcher.
    :return: service instance.
    """
    return BookService(session, storage, jobs)


def get_exercise_service(
    session: AsyncSession = Depends(get_db_session),
    storage: Storage = Depends(get_storage),
    registry: SubjectRegistry = Depends(get_subject_registry),
    jobs: JobDispatcher = Depends(get_job_dispatcher),
) -> ExerciseService:
    """
    Build an :class:`~app.services.content.exercise_service.ExerciseService`.

    :param session: asynchronous database session.
    :param storage: file storage.
    :param registry: subject modules.
    :param jobs: job dispatcher.
    :return: service instance.
    """
    return ExerciseService(session, storage, registry, jobs)


def get_file_service(storage: Storage = Depends(get_storage)) -> FileService:
    """
    Build a :class:`~app.services.file_service.FileService`.

    :param storage: file storage.
    :return: service instance.
    """
    return FileService(storage)


def get_drawing_service(
    session: AsyncSession = Depends(get_db_session),
    storage: Storage = Depends(get_storage),
) -> DrawingService:
    """
    Build a :class:`~app.services.content.drawing_service.DrawingService`.

    :param session: asynchronous database session.
    :param storage: file storage.
    :return: service instance.
    """
    return DrawingService(session, storage)


def get_translation_service(
    session: AsyncSession = Depends(get_db_session),
    storage: Storage = Depends(get_storage),
    registry: SubjectRegistry = Depends(get_subject_registry),
) -> TranslationService:
    """
    Build a :class:`~app.services.content.translation_service.TranslationService`.

    :param session: asynchronous database session.
    :param storage: file storage.
    :param registry: subject modules.
    :raises ServiceUnavailableError: if no DeepL key is configured.
    :return: service instance.
    """
    try:
        translator = build_translator(settings)
    except TranslationError as exc:
        raise ServiceUnavailableError("translation is not configured") from exc
    return TranslationService(session, translator, storage, registry, settings)



def get_llm(request: Request) -> LLMClient:
    """
    Return the LLM client built at startup.

    :param request: current request.
    :return: client shared across requests.
    """
    return request.app.state.llm

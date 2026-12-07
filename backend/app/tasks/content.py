"""Background tasks of the content pipeline: book import and extraction."""

import uuid

from taskiq import TaskiqDepends

from app.services.actor import Actor
from app.services.content.book_translation_service import BookTranslationService
from app.services.content.import_service import ImportService
from app.services.content.translation_service import TranslationService
from app.services.retelling.service import RetellingService
from app.tasks.broker import broker
from app.tasks.dependencies import (
    get_book_translation_service,
    get_import_service,
    get_retelling_service,
    get_system_actor,
    get_translation_service,
)

# Retries come from SmartRetryMiddleware on the broker via these labels.


@broker.task(task_name="content.import_book", retry_on_error=True, max_retries=3)
async def import_book(
    book_id: str,
    service: ImportService = TaskiqDepends(get_import_service),
    actor: Actor = TaskiqDepends(get_system_actor),
) -> None:
    """
    Render an uploaded book to pages and queue their extraction.

    :param book_id: id of the book.
    :param service: import service.
    :param actor: system actor.
    """
    await service.import_book(actor, uuid.UUID(book_id))


@broker.task(task_name="content.import_page", retry_on_error=True, max_retries=3)
async def import_page(
    page_id: str,
    service: ImportService = TaskiqDepends(get_import_service),
    actor: Actor = TaskiqDepends(get_system_actor),
) -> None:
    """
    Extract tasks from one book page.

    :param page_id: id of the page.
    :param service: import service.
    :param actor: system actor.
    """
    await service.extract_page(actor, uuid.UUID(page_id))


@broker.task(task_name="content.solve_exercise", retry_on_error=True, max_retries=3)
async def solve_exercise(
    exercise_id: str,
    service: ImportService = TaskiqDepends(get_import_service),
    actor: Actor = TaskiqDepends(get_system_actor),
) -> None:
    """
    Solve an imported task that has no answer and flag disagreements.

    :param exercise_id: id of the exercise.
    :param service: import service.
    :param actor: system actor.
    """
    await service.solve_exercise(actor, uuid.UUID(exercise_id))


@broker.task(
    task_name="content.embed_retelling_text", retry_on_error=True, max_retries=3
)
async def embed_retelling_text(
    exercise_id: str,
    service: RetellingService = TaskiqDepends(get_retelling_service),
    actor: Actor = TaskiqDepends(get_system_actor),
) -> None:
    """
    Compute the embeddings of a retelling source text.

    :param exercise_id: id of the exercise.
    :param service: retelling service.
    :param actor: system actor.
    """
    await service.embed_exercise(actor, uuid.UUID(exercise_id))


@broker.task(task_name="content.translate_book", retry_on_error=True, max_retries=2)
async def translate_book(
    book_id: str,
    language: str,
    family_id: str,
    service: BookTranslationService = TaskiqDepends(get_book_translation_service),
    actor: Actor = TaskiqDepends(get_system_actor),
) -> None:
    """
    Translate a whole book into another language for a family.

    :param book_id: id of the source book.
    :param language: target language code.
    :param family_id: id of the family that owns the translation.
    :param service: book translation service.
    :param actor: system actor.
    """
    await service.translate_book(
        actor, uuid.UUID(book_id), language, family_id=uuid.UUID(family_id)
    )


@broker.task(task_name="embeddings.reindex")
async def reindex_embeddings(
    service: RetellingService = TaskiqDepends(get_retelling_service),
    actor: Actor = TaskiqDepends(get_system_actor),
) -> None:
    """
    Queue the recomputation of every stale retelling embedding.

    Kick it by hand after changing the embedding model:
    ``taskiq`` ``broker.find_task("embeddings.reindex").kiq()``.

    :param service: retelling service.
    :param actor: system actor.
    """
    await service.reindex(actor)


@broker.task(task_name="content.translate_exercise", retry_on_error=True, max_retries=3)
async def translate_exercise(
    exercise_id: str,
    language: str,
    family_id: str,
    service: TranslationService = TaskiqDepends(get_translation_service),
    actor: Actor = TaskiqDepends(get_system_actor),
) -> None:
    """
    Translate one exercise into another language for a family.

    :param exercise_id: id of the exercise.
    :param language: target language code.
    :param family_id: id of the family that owns the translation.
    :param service: translation service.
    :param actor: system actor.
    """
    await service.translate_exercise(
        actor, uuid.UUID(exercise_id), language, family_id=uuid.UUID(family_id)
    )


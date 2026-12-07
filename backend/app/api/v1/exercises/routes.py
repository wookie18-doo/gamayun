import uuid

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status

from app.api.dependencies.actor import get_actor
from app.api.dependencies.content import (
    get_exercise_service,
    get_file_links,
    get_translation_service,
)
from app.api.dependencies.planning import get_generation_service
from app.api.v1.exercises.schema import (
    BulkApprove,
    BulkReject,
    PromptGenerateRequest,
    TranslationRequest,
    VariantRequest,
    ExerciseRead,
    ExerciseUpdate,
    to_exercise_read,
)
from app.config.settings import settings
from app.db.sql.models.enums import ExerciseStatus, Grade, Language, Track
from app.services.actor import Actor
from app.services.content.exercise_service import ExerciseService
from app.services.content.media_upload import MAX_FILES
from app.services.content.generation_service import GenerationService
from app.services.content.translation_service import TranslationService
from app.services.dto.exercise import ExerciseFilters
from app.services.dto.exercise import ExerciseUpdate as ExerciseChanges
from app.services.errors import ValidationError
from app.services.file_links import FileLinks

router = APIRouter()

_MAX_PAGE = 500
_MB = 1024 * 1024


@router.get("/exercises", response_model=list[ExerciseRead], tags=["exercises"])
async def list_exercises(
    book: uuid.UUID | None = None,
    status_: ExerciseStatus | None = Query(default=None, alias="status"),
    subject: str | None = None,
    task_type: str | None = None,
    grade: Grade | None = None,
    track: Track | None = None,
    language: Language | None = None,
    q: str | None = None,
    limit: int = Query(default=100, ge=1, le=_MAX_PAGE),
    offset: int = Query(default=0, ge=0),
    actor: Actor = Depends(get_actor),
    service: ExerciseService = Depends(get_exercise_service),
    links: FileLinks = Depends(get_file_links),
) -> list[ExerciseRead]:
    """
    List exercises visible to the current family.

    :param book: keep only this book.
    :param status_: keep only this review status.
    :param subject: keep only this subject code.
    :param task_type: keep only this task type code.
    :param grade: keep only this grade.
    :param track: keep only this track.
    :param language: keep only this language.
    :param q: text to look for in the exercise body.
    :param limit: page size.
    :param offset: rows to skip.
    :param actor: who is asking.
    :param service: exercise service.
    :param links: link builder.
    :return: exercises ordered by book and number.
    """
    filters = ExerciseFilters(
        book_id=book,
        status=status_,
        subject_code=subject,
        task_type_code=task_type,
        grade=grade,
        track=track,
        language=language,
        q=q,
        limit=limit,
        offset=offset,
    )
    rows = await service.list(actor, filters)
    return [await to_exercise_read(row, links) for row in rows]


@router.patch(
    "/exercises/{exercise_id}", response_model=ExerciseRead, tags=["exercises"]
)
async def update_exercise(
    exercise_id: uuid.UUID,
    payload: ExerciseUpdate,
    actor: Actor = Depends(get_actor),
    service: ExerciseService = Depends(get_exercise_service),
    links: FileLinks = Depends(get_file_links),
) -> ExerciseRead:
    """
    Edit an exercise; a public foreign one is edited on a family copy.

    :param exercise_id: exercise to edit.
    :param payload: fields to change.
    :param actor: who is asking.
    :param service: exercise service.
    :param links: link builder.
    :return: the edited exercise or its copy.
    """
    changes = ExerciseChanges(**payload.model_dump(exclude_unset=True))
    return await to_exercise_read(
        await service.update(actor, exercise_id, changes), links
    )


@router.post(
    "/exercises/bulk-approve", response_model=list[ExerciseRead], tags=["exercises"]
)
async def bulk_approve_exercises(
    payload: BulkApprove,
    actor: Actor = Depends(get_actor),
    service: ExerciseService = Depends(get_exercise_service),
    links: FileLinks = Depends(get_file_links),
) -> list[ExerciseRead]:
    """
    Approve candidates, or rejected exercises after a correction.

    :param payload: ids to approve.
    :param actor: who is asking.
    :param service: exercise service.
    :param links: link builder.
    :return: the approved exercises.
    """
    rows = await service.bulk_approve(actor, payload.ids)
    return [await to_exercise_read(row, links) for row in rows]


@router.delete(
    "/exercises/{exercise_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["exercises"],
)
async def delete_exercise(
    exercise_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    service: ExerciseService = Depends(get_exercise_service),
) -> Response:
    """
    Delete a candidate or rejected exercise of the current family.

    :param exercise_id: exercise to delete.
    :param actor: who is asking.
    :param service: exercise service.
    :return: an empty response.
    """
    await service.delete(actor, exercise_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/exercises/{exercise_id}/variants",
    response_model=ExerciseRead,
    status_code=status.HTTP_201_CREATED,
    tags=["exercises"],
)
async def create_variant(
    exercise_id: uuid.UUID,
    payload: VariantRequest,
    actor: Actor = Depends(get_actor),
    service: GenerationService = Depends(get_generation_service),
    links: FileLinks = Depends(get_file_links),
) -> ExerciseRead:
    """
    Write a new candidate exercise in the manner of an existing one.

    :param exercise_id: exercise to take as the pattern.
    :param payload: wish and difficulty change.
    :param actor: who is asking.
    :param service: generation service.
    :param links: link builder.
    :return: the new candidate; it joins the base when a week using it is approved.
    """
    dto = await service.variant(
        actor, exercise_id, hint=payload.hint, level_delta=payload.level_delta
    )
    return await to_exercise_read(dto, links)


@router.post(
    "/exercises/{exercise_id}/translations",
    response_model=ExerciseRead,
    status_code=status.HTTP_201_CREATED,
    tags=["exercises"],
)
async def translate_exercise(
    exercise_id: uuid.UUID,
    payload: TranslationRequest,
    actor: Actor = Depends(get_actor),
    service: TranslationService = Depends(get_translation_service),
    links: FileLinks = Depends(get_file_links),
) -> ExerciseRead:
    """
    Translate an exercise, or return the translation that already exists.

    :param exercise_id: exercise to translate.
    :param payload: target language code.
    :param actor: who is asking.
    :param service: translation service.
    :param links: link builder.
    :return: the translation, a candidate owned by the family.
    """
    dto = await service.translate_exercise(actor, exercise_id, payload.language)
    return await to_exercise_read(dto, links)


@router.get(
    "/exercises/{exercise_id}/translations",
    response_model=list[ExerciseRead],
    tags=["exercises"],
)
async def list_translations(
    exercise_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    service: TranslationService = Depends(get_translation_service),
    links: FileLinks = Depends(get_file_links),
) -> list[ExerciseRead]:
    """
    List the translations of an exercise the family may see.

    :param exercise_id: translated exercise.
    :param actor: who is asking.
    :param service: translation service.
    :param links: link builder.
    :return: translations ordered by language.
    """
    rows = await service.list_translations(actor, exercise_id)
    return [await to_exercise_read(row, links) for row in rows]



@router.post(
    "/exercises/reject", response_model=list[ExerciseRead], tags=["exercises"]
)
async def reject_exercises(
    payload: BulkReject,
    actor: Actor = Depends(get_actor),
    service: ExerciseService = Depends(get_exercise_service),
    links: FileLinks = Depends(get_file_links),
) -> list[ExerciseRead]:
    """
    Reject candidates of the current family; the importer will not offer them again.

    :param payload: ids to reject.
    :param actor: who is asking.
    :param service: exercise service.
    :param links: link builder.
    :return: the rejected exercises.
    """
    rows = await service.reject(actor, payload.ids)
    return [await to_exercise_read(row, links) for row in rows]


@router.post(
    "/exercises/generate",
    response_model=list[ExerciseRead],
    status_code=status.HTTP_201_CREATED,
    tags=["exercises"],
)
async def generate_from_prompt(
    payload: PromptGenerateRequest,
    actor: Actor = Depends(get_actor),
    service: GenerationService = Depends(get_generation_service),
    links: FileLinks = Depends(get_file_links),
) -> list[ExerciseRead]:
    """
    Write candidate exercises from the parent's own prompt.

    :param payload: subject, prompt, amount and the level of the exercises.
    :param actor: who is asking.
    :param service: generation service.
    :param links: link builder.
    :return: new candidates; they join the base when a week using them is approved.
    """
    dtos = await service.from_prompt(
        actor,
        subject_code=payload.subject_code,
        prompt=payload.prompt,
        count=payload.count,
        grade=payload.grade,
        track=payload.track,
        level=payload.level,
        language=payload.language,
        task_type_code=payload.task_type_code,
    )
    return [await to_exercise_read(dto, links) for dto in dtos]


@router.put(
    "/exercises/{exercise_id}/media",
    response_model=ExerciseRead,
    tags=["exercises"],
)
async def replace_exercise_media(
    exercise_id: uuid.UUID,
    files: list[UploadFile] = File(...),
    actor: Actor = Depends(get_actor),
    service: ExerciseService = Depends(get_exercise_service),
    links: FileLinks = Depends(get_file_links),
) -> ExerciseRead:
    """
    Replace all pictures of a candidate or rejected exercise.

    :param exercise_id: exercise to change.
    :param files: one to five PNG, JPEG or WEBP pictures, in display order.
    :param actor: who is asking.
    :param service: exercise service.
    :param links: link builder.
    :return: the exercise, or its private copy if it was another family's.
    """
    data = await _read_pictures(files)
    return await to_exercise_read(
        await service.replace_media(actor, exercise_id, data), links
    )



@router.delete(
    "/exercises/{exercise_id}/media",
    response_model=ExerciseRead,
    tags=["exercises"],
)
async def clear_exercise_media(
    exercise_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    service: ExerciseService = Depends(get_exercise_service),
    links: FileLinks = Depends(get_file_links),
) -> ExerciseRead:
    """
    Remove all pictures of a candidate or rejected exercise.

    :param exercise_id: exercise to change.
    :param actor: who is asking.
    :param service: exercise service.
    :param links: link builder.
    :return: the exercise, or its private copy, without pictures.
    """
    return await to_exercise_read(await service.clear_media(actor, exercise_id), links)


@router.put(
    "/exercises/{exercise_id}/answer-media",
    response_model=ExerciseRead,
    tags=["exercises"],
)
async def replace_exercise_answer_media(
    exercise_id: uuid.UUID,
    files: list[UploadFile] = File(...),
    actor: Actor = Depends(get_actor),
    service: ExerciseService = Depends(get_exercise_service),
    links: FileLinks = Depends(get_file_links),
) -> ExerciseRead:
    """
    Replace the answer pictures of a candidate or rejected exercise.

    For a task that cannot be answered in text, such as a drawing. The child
    never receives these pictures; the parent sees them while reviewing.

    :param exercise_id: exercise to change.
    :param files: one to five PNG, JPEG or WEBP pictures, in display order.
    :param actor: who is asking.
    :param service: exercise service.
    :param links: link builder.
    :return: the exercise, or its private copy if it was another family's.
    """
    data = await _read_pictures(files)
    return await to_exercise_read(
        await service.replace_answer_media(actor, exercise_id, data), links
    )


@router.delete(
    "/exercises/{exercise_id}/answer-media",
    response_model=ExerciseRead,
    tags=["exercises"],
)
async def clear_exercise_answer_media(
    exercise_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    service: ExerciseService = Depends(get_exercise_service),
    links: FileLinks = Depends(get_file_links),
) -> ExerciseRead:
    """
    Remove the answer pictures of a candidate or rejected exercise.

    :param exercise_id: exercise to change.
    :param actor: who is asking.
    :param service: exercise service.
    :param links: link builder.
    :return: the exercise, or its private copy, without answer pictures.
    """
    return await to_exercise_read(
        await service.clear_answer_media(actor, exercise_id), links
    )


async def _read_pictures(files: list[UploadFile]) -> list[bytes]:
    if len(files) > MAX_FILES:
        raise ValidationError(f"at most {MAX_FILES} pictures are allowed")
    limit = settings.max_upload_mb * _MB
    # One byte over the limit is enough for the service to refuse the file
    return [await file.read(limit + 1) for file in files]


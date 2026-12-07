import uuid

from fastapi import APIRouter, Depends, Query

from app.api.dependencies.actor import get_actor
from app.api.dependencies.content import get_file_links
from app.api.dependencies.planning import get_review_service
from app.api.v1.review.schema import (
    ConfirmAiRequest,
    ReviewItemRead,
    to_review_item_read,
)
from app.services.actor import Actor
from app.services.checking.review_service import ReviewService
from app.services.dto.checking import AssignmentResultDTO, ResultInput
from app.services.file_links import FileLinks

router = APIRouter()


@router.get("/review-queue", response_model=list[ReviewItemRead], tags=["review"])
async def review_queue(
    child: uuid.UUID | None = Query(default=None),
    actor: Actor = Depends(get_actor),
    service: ReviewService = Depends(get_review_service),
    links: FileLinks = Depends(get_file_links),
) -> list[ReviewItemRead]:
    """
    List the tasks waiting for a parent, the doubtful ones first.

    :param child: keep only this child's tasks.
    :param actor: who is asking.
    :param service: review service.
    :param links: link builder.
    :return: queue items with AI hints and signed file links.
    """
    return [
        await to_review_item_read(item, links)
        for item in await service.queue(actor, child)
    ]


@router.post(
    "/review/confirm-ai",
    response_model=list[AssignmentResultDTO],
    tags=["review"],
)
async def confirm_ai(
    payload: ConfirmAiRequest,
    actor: Actor = Depends(get_actor),
    service: ReviewService = Depends(get_review_service),
) -> list[AssignmentResultDTO]:
    """
    Trust the AI on a batch of tasks: correct is done, incorrect is not done.

    :param payload: assignment ids.
    :param actor: who is asking.
    :param service: review service.
    :return: the results written.
    """
    return await service.confirm_ai(actor, payload.ids)


@router.post(
    "/assignments/{assignment_id}/result",
    response_model=AssignmentResultDTO,
    tags=["review"],
)
async def set_result(
    assignment_id: uuid.UUID,
    payload: ResultInput,
    actor: Actor = Depends(get_actor),
    service: ReviewService = Depends(get_review_service),
) -> AssignmentResultDTO:
    """
    Set the parent's own result for a task, or correct an earlier one.

    :param assignment_id: assignment id.
    :param payload: ``done`` or ``not_done``, an optional mark and comment.
    :param actor: who is asking.
    :param service: review service.
    :return: the stored result.
    """
    return await service.set_result(actor, assignment_id, payload)

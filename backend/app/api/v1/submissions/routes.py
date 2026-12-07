import uuid
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.dependencies.actor import get_actor
from app.api.dependencies.content import get_file_links
from app.api.dependencies.planning import get_submission_service
from app.db.sql.models.enums import SubmissionKind
from app.services.actor import Actor
from app.services.checking.submission_service import SubmissionService
from app.services.file_links import FileLinks

router = APIRouter()


class SubmissionRead(BaseModel):
    """Represents a submission; files are signed links."""

    id: uuid.UUID
    child_id: uuid.UUID
    kind: SubmissionKind
    assignment_ids: list[uuid.UUID]
    file_urls: list[str]
    created_at: datetime


@router.get(
    "/submissions/{submission_id}", response_model=SubmissionRead, tags=["review"]
)
async def get_submission(
    submission_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    service: SubmissionService = Depends(get_submission_service),
    links: FileLinks = Depends(get_file_links),
) -> SubmissionRead:
    """
    Read a submission of the family with signed links to its files.

    :param submission_id: submission id.
    :param actor: who is asking.
    :param service: submission service.
    :param links: link builder.
    :return: the submission.
    """
    dto = await service.get(actor, submission_id)
    return SubmissionRead(
        **dto.model_dump(exclude={"file_keys"}),
        file_urls=await links.urls_for(dto.file_keys),
    )

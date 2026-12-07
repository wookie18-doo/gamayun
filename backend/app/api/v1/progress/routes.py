import uuid

from fastapi import APIRouter, Depends

from app.api.dependencies.actor import get_actor
from app.api.dependencies.planning import get_progress_service
from app.services.actor import Actor
from app.services.dto.progress import ProgressDTO
from app.services.progress_service import ProgressService

router = APIRouter()


@router.get(
    "/children/{child_id}/progress", response_model=ProgressDTO, tags=["progress"]
)
async def get_progress(
    child_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    service: ProgressService = Depends(get_progress_service),
) -> ProgressDTO:
    """
    Read a child's levels per topic, typical errors and current week.

    :param child_id: child user id.
    :param actor: who is asking.
    :param service: progress service.
    :return: the progress.
    """
    return await service.get_progress(actor, child_id)

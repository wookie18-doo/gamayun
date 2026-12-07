from fastapi import APIRouter, Depends

from app.api.dependencies.actor import get_actor
from app.api.dependencies.subjects import get_subject_service
from app.api.v1.subjects.schema import SubjectRead
from app.services.actor import Actor
from app.services.dto.subject import SubjectDTO
from app.services.subject_service import SubjectService

router = APIRouter()


@router.get("/subjects", response_model=list[SubjectRead], tags=["subjects"])
async def list_subjects(
    _: Actor = Depends(get_actor),
    service: SubjectService = Depends(get_subject_service),
) -> list[SubjectDTO]:
    """
    List subjects with their task types and topics.

    :param _: who is asking; any authenticated member may read the catalog.
    :param service: subject service.
    :return: enabled subjects.
    """
    return await service.list()

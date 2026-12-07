import uuid

from fastapi import APIRouter, Depends, status

from app.api.dependencies.actor import get_actor
from app.api.dependencies.family import get_child_service
from app.api.dependencies.users import get_user_service
from app.api.v1.children.schema import (
    ChildCreate,
    ChildProfileRead,
    ChildProfileUpdate,
    ChildRead,
)
from app.services.actor import Actor
from app.services.child_service import ChildService
from app.services.dto.child import ChildProfileDTO
from app.services.dto.child import ChildProfileUpdate as ChildProfileChanges
from app.services.dto.user import UserDTO
from app.services.user_service import UserService

router = APIRouter()


@router.post(
    "/children",
    response_model=ChildRead,
    status_code=status.HTTP_201_CREATED,
    tags=["children"],
)
async def create_child(
    payload: ChildCreate,
    actor: Actor = Depends(get_actor),
    user_service: UserService = Depends(get_user_service),
) -> UserDTO:
    """
    Create a child in the current family.

    :param payload: child name and grade.
    :param actor: who is asking.
    :param user_service: user service.
    :return: the created child.
    """
    return await user_service.create_child(
        actor, payload.first_name, payload.last_name, payload.grade
    )


@router.patch(
    "/children/{child_id}", response_model=ChildProfileRead, tags=["children"]
)
async def update_child(
    child_id: uuid.UUID,
    payload: ChildProfileUpdate,
    actor: Actor = Depends(get_actor),
    service: ChildService = Depends(get_child_service),
) -> ChildProfileDTO:
    """
    Change a child's grade, language, schedule and reminders.

    :param child_id: child to change.
    :param payload: fields to change.
    :param actor: who is asking.
    :param service: child service.
    :return: the updated study settings.
    """
    changes = ChildProfileChanges.model_validate(payload.model_dump(exclude_unset=True))
    return await service.update_profile(actor, child_id, changes)


@router.get(
    "/children/{child_id}", response_model=ChildProfileRead, tags=["children"]
)
async def read_child(
    child_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    service: ChildService = Depends(get_child_service),
) -> ChildProfileDTO:
    """
    Read a child's grade, language, schedule and reminders.

    :param child_id: child to read.
    :param actor: who is asking.
    :param service: child service.
    :return: the study settings.
    """
    return await service.get_profile(actor, child_id)

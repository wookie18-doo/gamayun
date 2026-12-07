import uuid

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies.actor import get_actor
from app.api.dependencies.family import get_family_service
from app.api.v1.family.schema import (
    FamilyRead,
    FamilyUpdate,
    FamilyUserRead,
    FamilyUserUpdate,
)
from app.services.actor import Actor
from app.services.dto.family import FamilyDTO, FamilyUserDTO
from app.services.family_service import FamilyService

router = APIRouter()


@router.get("/family", response_model=FamilyRead, tags=["family"])
async def read_family(
    actor: Actor = Depends(get_actor),
    service: FamilyService = Depends(get_family_service),
) -> FamilyDTO:
    """
    Return the current user's family.

    :param actor: who is asking.
    :param service: family service.
    :return: the family.
    """
    return await service.get(actor)


@router.patch("/family", response_model=FamilyRead, tags=["family"])
async def update_family(
    payload: FamilyUpdate,
    actor: Actor = Depends(get_actor),
    service: FamilyService = Depends(get_family_service),
) -> FamilyDTO:
    """
    Change family settings.

    :param payload: fields to change.
    :param actor: who is asking.
    :param service: family service.
    :return: the updated family.
    """
    return await service.update(actor, payload.name, payload.timezone)


@router.get("/family/users", response_model=list[FamilyUserRead], tags=["family"])
async def list_family_users(
    actor: Actor = Depends(get_actor),
    service: FamilyService = Depends(get_family_service),
) -> list[FamilyUserDTO]:
    """
    List members of the current family.

    :param actor: who is asking.
    :param service: family service.
    :return: the members.
    """
    return await service.list_users(actor)


@router.patch("/family/users/{user_id}", response_model=FamilyUserRead, tags=["family"])
async def update_family_user(
    user_id: uuid.UUID,
    payload: FamilyUserUpdate,
    actor: Actor = Depends(get_actor),
    service: FamilyService = Depends(get_family_service),
) -> FamilyUserDTO:
    """
    Change a member's role or activity.

    :param user_id: member to change.
    :param payload: fields to change.
    :param actor: who is asking.
    :param service: family service.
    :return: the updated member.
    """
    return await service.update_user(
        actor, user_id, role=payload.role, is_active=payload.is_active
    )


@router.delete(
    "/family/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["family"],
)
async def delete_family_user(
    user_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    service: FamilyService = Depends(get_family_service),
) -> Response:
    """
    Delete a member with their data.

    :param user_id: member to delete.
    :param actor: who is asking.
    :param service: family service.
    :return: an empty response.
    """
    await service.remove_user(actor, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

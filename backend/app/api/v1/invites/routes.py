import base64
import uuid

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies.actor import get_actor
from app.api.dependencies.invites import get_invite_service
from app.api.v1.invites.schema import InviteCreate, InviteCreatedRead, InviteRead
from app.services.actor import Actor
from app.services.dto.invite import InviteDTO
from app.services.invite_service import InviteService

router = APIRouter()


@router.post(
    "/invites",
    response_model=InviteCreatedRead,
    status_code=status.HTTP_201_CREATED,
    tags=["invites"],
)
async def create_invite(
    payload: InviteCreate,
    actor: Actor = Depends(get_actor),
    service: InviteService = Depends(get_invite_service),
) -> InviteCreatedRead:
    """
    Create an invite; the code and QR image are shown only in this response.

    :param payload: role to invite and, for a child, the child to bind.
    :param actor: who is asking.
    :param service: invite service.
    :return: the code, its deep link and the QR image as base64 PNG.
    """
    created = await service.create(actor, payload.role, payload.child_user_id)
    return InviteCreatedRead(
        code=created.code,
        deep_link=created.deep_link,
        qr_png_base64=base64.b64encode(created.qr_png).decode(),
    )


@router.get("/invites", response_model=list[InviteRead], tags=["invites"])
async def list_invites(
    actor: Actor = Depends(get_actor),
    service: InviteService = Depends(get_invite_service),
) -> list[InviteDTO]:
    """
    List invites of the current family.

    :param actor: who is asking.
    :param service: invite service.
    :return: the invites, newest first.
    """
    return await service.list(actor)


@router.delete(
    "/invites/{invite_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["invites"],
)
async def revoke_invite(
    invite_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    service: InviteService = Depends(get_invite_service),
) -> Response:
    """
    Revoke an unused invite.

    :param invite_id: invite to revoke.
    :param actor: who is asking.
    :param service: invite service.
    :return: an empty response.
    """
    await service.revoke(actor, invite_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

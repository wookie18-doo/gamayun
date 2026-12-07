import uuid

from fastapi import APIRouter, Depends

from app.api.dependencies.actor import get_actor
from app.api.dependencies.planning import get_plan_service
from app.services.actor import Actor
from app.services.dto.plan import PlanDTO, PlanUpdate
from app.services.planning.plan_service import PlanService

router = APIRouter()


@router.get("/children/{child_id}/plan", response_model=PlanDTO, tags=["plan"])
async def get_plan(
    child_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    service: PlanService = Depends(get_plan_service),
) -> PlanDTO:
    """
    Read a child's week plan with the per-cell task counts.

    :param child_id: child user id.
    :param actor: who is asking.
    :param service: plan service.
    :return: the plan.
    """
    return await service.get_plan(actor, child_id)


@router.put("/children/{child_id}/plan", response_model=PlanDTO, tags=["plan"])
async def set_plan(
    child_id: uuid.UUID,
    payload: PlanUpdate,
    actor: Actor = Depends(get_actor),
    service: PlanService = Depends(get_plan_service),
) -> PlanDTO:
    """
    Replace a child's week plan.

    :param child_id: child user id.
    :param payload: weekly total, subject and type shares, languages, books.
    :param actor: who is asking.
    :param service: plan service.
    :return: the stored plan.
    """
    return await service.set_plan(actor, child_id, payload)

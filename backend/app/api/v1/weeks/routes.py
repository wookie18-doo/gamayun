import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.dependencies.actor import get_actor
from app.api.dependencies.content import get_file_links
from app.api.dependencies.planning import get_week_service
from app.api.v1.weeks.schema import (
    ApproveRequest,
    AssignmentAdd,
    AssignmentRead,
    RescheduleRequest,
    WeekCreate,
    WeekRead,
    to_assignment_read,
    to_week_read,
)
from app.services.actor import Actor
from app.services.dto.week import AssignmentPatch, WeekSummaryDTO, Wish
from app.services.file_links import FileLinks
from app.services.planning.week_service import WeekService

router = APIRouter()


@router.get(
    "/children/{child_id}/weeks",
    response_model=list[WeekSummaryDTO],
    tags=["weeks"],
)
async def list_weeks(
    child_id: uuid.UUID,
    from_: date | None = Query(default=None, alias="from"),
    actor: Actor = Depends(get_actor),
    service: WeekService = Depends(get_week_service),
) -> list[WeekSummaryDTO]:
    """
    List a child's weeks, newest first.

    :param child_id: child user id.
    :param from_: keep weeks starting on or after this date.
    :param actor: who is asking.
    :param service: week service.
    :return: week summaries with task counts.
    """
    return await service.list_weeks(actor, child_id, from_)


@router.post(
    "/children/{child_id}/weeks",
    response_model=WeekRead,
    status_code=status.HTTP_201_CREATED,
    tags=["weeks"],
)
async def build_draft(
    child_id: uuid.UUID,
    payload: WeekCreate,
    actor: Actor = Depends(get_actor),
    service: WeekService = Depends(get_week_service),
    links: FileLinks = Depends(get_file_links),
) -> WeekRead:
    """
    Build the draft of a week; returns the week if it already exists.

    :param child_id: child user id.
    :param payload: first day of the week.
    :param actor: who is asking.
    :param service: week service.
    :param links: link builder.
    :return: the draft with its assignments.
    """
    return await to_week_read(
        await service.build_draft(actor, child_id, payload.starts_on), links
    )


@router.get("/weeks/{week_id}", response_model=WeekRead, tags=["weeks"])
async def get_week(
    week_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    service: WeekService = Depends(get_week_service),
    links: FileLinks = Depends(get_file_links),
) -> WeekRead:
    """
    Read a week with its assignments.

    :param week_id: week id.
    :param actor: who is asking.
    :param service: week service.
    :param links: link builder.
    :return: the week.
    """
    return await to_week_read(await service.get(actor, week_id), links)


@router.post("/weeks/{week_id}/regenerate", response_model=WeekRead, tags=["weeks"])
async def regenerate_week(
    week_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    service: WeekService = Depends(get_week_service),
    links: FileLinks = Depends(get_file_links),
) -> WeekRead:
    """
    Rebuild every task that is not locked or carried over.

    :param week_id: draft week.
    :param actor: who is asking.
    :param service: week service.
    :param links: link builder.
    :return: the rebuilt draft.
    """
    return await to_week_read(await service.regenerate_all(actor, week_id), links)


@router.post("/weeks/{week_id}/approve", response_model=WeekRead, tags=["weeks"])
async def approve_week(
    week_id: uuid.UUID,
    payload: ApproveRequest,
    actor: Actor = Depends(get_actor),
    service: WeekService = Depends(get_week_service),
    links: FileLinks = Depends(get_file_links),
) -> WeekRead:
    """
    Approve a week: send it now or schedule it.

    :param week_id: week to approve.
    :param payload: sending time; empty or past sends now.
    :param actor: who is asking.
    :param service: week service.
    :param links: link builder.
    :return: the approved week.
    """
    return await to_week_read(
        await service.approve(actor, week_id, payload.send_at), links
    )


@router.post("/weeks/{week_id}/reschedule", response_model=WeekRead, tags=["weeks"])
async def reschedule_week(
    week_id: uuid.UUID,
    payload: RescheduleRequest,
    actor: Actor = Depends(get_actor),
    service: WeekService = Depends(get_week_service),
    links: FileLinks = Depends(get_file_links),
) -> WeekRead:
    """
    Change the sending time of a scheduled week.

    :param week_id: scheduled week.
    :param payload: new sending time.
    :param actor: who is asking.
    :param service: week service.
    :param links: link builder.
    :return: the week.
    """
    return await to_week_read(
        await service.reschedule(actor, week_id, payload.send_at), links
    )


@router.post("/weeks/{week_id}/unschedule", response_model=WeekRead, tags=["weeks"])
async def unschedule_week(
    week_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    service: WeekService = Depends(get_week_service),
    links: FileLinks = Depends(get_file_links),
) -> WeekRead:
    """
    Take a scheduled week back to a draft.

    :param week_id: scheduled week.
    :param actor: who is asking.
    :param service: week service.
    :param links: link builder.
    :return: the draft.
    """
    return await to_week_read(await service.unschedule(actor, week_id), links)


@router.post(
    "/weeks/{week_id}/assignments",
    response_model=AssignmentRead,
    status_code=status.HTTP_201_CREATED,
    tags=["weeks"],
)
async def add_assignment(
    week_id: uuid.UUID,
    payload: AssignmentAdd,
    actor: Actor = Depends(get_actor),
    service: WeekService = Depends(get_week_service),
    links: FileLinks = Depends(get_file_links),
) -> AssignmentRead:
    """
    Add an exercise of the base to a draft week.

    :param week_id: draft week.
    :param payload: exercise to add.
    :param actor: who is asking.
    :param service: week service.
    :param links: link builder.
    :return: the new assignment.
    """
    return await to_assignment_read(
        await service.add(actor, week_id, payload.exercise_id), links
    )


@router.post(
    "/assignments/{assignment_id}/regenerate",
    response_model=AssignmentRead,
    tags=["weeks"],
)
async def regenerate_assignment(
    assignment_id: uuid.UUID,
    wish: Wish | None = None,
    actor: Actor = Depends(get_actor),
    service: WeekService = Depends(get_week_service),
    links: FileLinks = Depends(get_file_links),
) -> AssignmentRead:
    """
    Replace one task, optionally with a wish such as "easier".

    :param assignment_id: assignment to replace.
    :param wish: level change, task type, topic, grade, track, language, note.
    :param actor: who is asking.
    :param service: week service.
    :param links: link builder.
    :return: the assignment with its new exercise.
    """
    return await to_assignment_read(
        await service.regenerate_one(actor, assignment_id, wish), links
    )


@router.patch(
    "/assignments/{assignment_id}", response_model=AssignmentRead, tags=["weeks"]
)
async def update_assignment(
    assignment_id: uuid.UUID,
    payload: AssignmentPatch,
    actor: Actor = Depends(get_actor),
    service: WeekService = Depends(get_week_service),
    links: FileLinks = Depends(get_file_links),
) -> AssignmentRead:
    """
    Lock a task and/or edit it on a copy of its exercise.

    :param assignment_id: assignment to change.
    :param payload: new lock state and/or exercise changes.
    :param actor: who is asking.
    :param service: week service.
    :param links: link builder.
    :return: the assignment.
    """
    return await to_assignment_read(
        await service.update_assignment(actor, assignment_id, payload), links
    )


@router.delete(
    "/assignments/{assignment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    tags=["weeks"],
)
async def remove_assignment(
    assignment_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    service: WeekService = Depends(get_week_service),
) -> None:
    """
    Remove a task from a draft week.

    :param assignment_id: assignment to remove.
    :param actor: who is asking.
    :param service: week service.
    """
    await service.remove(actor, assignment_id)

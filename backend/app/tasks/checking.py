"""Background tasks of checking: the AI pass over a child's submission."""

import uuid

from taskiq import TaskiqDepends

from app.services.actor import Actor
from app.services.checking.check_service import CheckService
from app.tasks.broker import broker
from app.tasks.dependencies import get_check_service, get_system_actor


@broker.task(task_name="checking.check_submission", retry_on_error=True, max_retries=3)
async def check_submission(
    submission_id: str,
    service: CheckService = TaskiqDepends(get_check_service),
    actor: Actor = TaskiqDepends(get_system_actor),
) -> None:
    """
    Read and check the tasks of one submission.

    :param submission_id: id of the submission.
    :param service: check service.
    :param actor: system actor.
    """
    await service.run(actor, uuid.UUID(submission_id))

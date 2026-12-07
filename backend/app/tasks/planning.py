"""Scheduled task of planning: one tick a minute decides what is due."""

from loguru import logger
from taskiq import TaskiqDepends

from app.services.actor import Actor
from app.services.planning.tick_service import TickService
from app.tasks.broker import broker
from app.tasks.dependencies import get_system_actor, get_tick_service


@broker.task(task_name="planning.tick", schedule=[{"cron": "* * * * *"}])
async def tick(
    service: TickService = TaskiqDepends(get_tick_service),
    actor: Actor = TaskiqDepends(get_system_actor),
) -> None:
    """
    Send due weeks, build drafts, close finished weeks and send reminders.

    :param service: tick service.
    :param actor: system actor.
    """
    report = await service.run(actor)
    if any((report.sent, report.drafts, report.closed, report.reminders)):
        logger.info("tick: {}", report)

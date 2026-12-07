"""Scheduled housekeeping: old files, stale invites, stuck work."""

from datetime import timedelta

from loguru import logger
from taskiq import TaskiqDepends

from app.config.settings import settings
from app.services.actor import Actor
from app.services.checking.check_service import CheckService
from app.services.maintenance_service import MaintenanceService
from app.tasks.broker import broker
from app.tasks.dependencies import (
    get_check_service,
    get_maintenance_service,
    get_system_actor,
)

STUCK_IMPORT_AFTER = timedelta(minutes=15)
STUCK_CHECK_AFTER = timedelta(minutes=10)


@broker.task(task_name="maintenance.cleanup_files", schedule=[{"cron": "0 3 * * *"}])
async def cleanup_files(
    service: MaintenanceService = TaskiqDepends(get_maintenance_service),
    actor: Actor = TaskiqDepends(get_system_actor),
) -> None:
    """
    Delete photos and recordings older than the retention time.

    :param service: maintenance service.
    :param actor: system actor.
    """
    removed = await service.cleanup_files(actor, settings.file_retention_days)
    logger.info("removed {} old files", removed)


@broker.task(task_name="maintenance.expire_invites", schedule=[{"cron": "0 * * * *"}])
async def expire_invites(
    service: MaintenanceService = TaskiqDepends(get_maintenance_service),
    actor: Actor = TaskiqDepends(get_system_actor),
) -> None:
    """
    Delete invites that expired unused.

    :param service: maintenance service.
    :param actor: system actor.
    """
    await service.expire_invites(actor)


@broker.task(task_name="maintenance.requeue_imports", schedule=[{"cron": "*/10 * * * *"}])
async def requeue_imports(
    service: MaintenanceService = TaskiqDepends(get_maintenance_service),
    actor: Actor = TaskiqDepends(get_system_actor),
) -> None:
    """
    Start book imports again that stopped moving.

    :param service: maintenance service.
    :param actor: system actor.
    """
    await service.requeue_imports(actor, STUCK_IMPORT_AFTER)


@broker.task(
    task_name="maintenance.rescue_submissions", schedule=[{"cron": "*/5 * * * *"}]
)
async def rescue_submissions(
    service: CheckService = TaskiqDepends(get_check_service),
    actor: Actor = TaskiqDepends(get_system_actor),
) -> None:
    """
    Hand submissions nobody managed to check to the parent.

    :param service: check service.
    :param actor: system actor.
    """
    await service.rescue_stuck(actor, STUCK_CHECK_AFTER)

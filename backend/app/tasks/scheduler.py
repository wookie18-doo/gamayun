"""Taskiq scheduler entrypoint: ``taskiq scheduler app.tasks.scheduler:scheduler``."""

from taskiq import TaskiqScheduler
from taskiq.schedule_sources import LabelScheduleSource

from app.tasks import checking, content, maintenance, notify, planning  # noqa: F401
from app.tasks.broker import broker

scheduler = TaskiqScheduler(broker=broker, sources=[LabelScheduleSource(broker)])

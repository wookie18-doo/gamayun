from taskiq.schedule_sources import LabelScheduleSource

from app.tasks.broker import broker
from app.tasks.scheduler import scheduler


def test_scheduler_uses_label_source() -> None:
    """The scheduler reads schedules from task labels."""
    assert any(isinstance(s, LabelScheduleSource) for s in scheduler.sources)


def test_scheduler_bound_to_app_broker() -> None:
    """The scheduler shares the application broker."""
    assert scheduler.broker is broker

import pytest
from taskiq import InMemoryBroker

from app.libs.jobs.dispatcher import TaskiqJobDispatcher, UnknownJobError
from tests.fakes import FakeJobDispatcher


async def test_dispatch_known_task_enqueues() -> None:
    """Dispatching a registered name runs the task with the given args."""
    broker = InMemoryBroker()
    seen: list[tuple[int, str]] = []

    @broker.task(task_name="demo.job")
    async def demo(x: int, label: str = "") -> None:
        seen.append((x, label))

    await TaskiqJobDispatcher(broker).dispatch("demo.job", 5, label="a")
    await broker.wait_all()

    assert seen == [(5, "a")]


async def test_dispatch_unknown_task_raises() -> None:
    """Dispatching an unregistered name raises UnknownJobError."""
    with pytest.raises(UnknownJobError, match=r"nope\.job"):
        await TaskiqJobDispatcher(InMemoryBroker()).dispatch("nope.job")


async def test_fake_dispatcher_records_calls() -> None:
    """The fake keeps name, args and kwargs of each call."""
    fake = FakeJobDispatcher()
    await fake.dispatch("a.job", 1, k=2)
    assert fake.calls == [("a.job", (1,), {"k": 2})]

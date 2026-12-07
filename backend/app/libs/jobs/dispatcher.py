"""Dispatch background jobs by name without depending on a task framework."""

from typing import Any, Protocol


class JobDispatcher(Protocol):
    """Enqueues a background job by its registered name."""

    async def dispatch(self, name: str, *args: Any, **kwargs: Any) -> None:
        """
        Enqueue a job.

        :param name: registered job name.
        :param args: positional job arguments.
        :param kwargs: keyword job arguments.
        """


class UnknownJobError(LookupError):
    """Raised when no job is registered under the requested name."""


class _EnqueueableTask(Protocol):
    """Task handle that can be sent to the queue."""

    async def kiq(self, *args: Any, **kwargs: Any) -> Any:
        """Send the task call to the queue."""


class _TaskRegistry(Protocol):
    """Broker-like object that resolves tasks by name."""

    def find_task(self, task_name: str) -> _EnqueueableTask | None:
        """Return the task registered under the name or None."""


class TaskiqJobDispatcher:
    """JobDispatcher backed by a Taskiq broker."""

    def __init__(self, broker: _TaskRegistry) -> None:
        """
        Create the dispatcher.

        :param broker: Taskiq broker (any object with ``find_task``).
        """
        self._broker = broker

    async def dispatch(self, name: str, *args: Any, **kwargs: Any) -> None:
        """
        Enqueue a job through the broker.

        :param name: registered job name.
        :param args: positional job arguments.
        :param kwargs: keyword job arguments.
        :raises UnknownJobError: if no task is registered under the name.
        """
        task = self._broker.find_task(name)
        if task is None:
            raise UnknownJobError(name)
        await task.kiq(*args, **kwargs)

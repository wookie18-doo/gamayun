"""Side effects that must run only after the transaction has committed."""

from collections.abc import Awaitable, Callable

from loguru import logger
from sqlmodel.ext.asyncio.session import AsyncSession

AfterCommitCallback = Callable[[], Awaitable[None]]

_INFO_KEY = "after_commit"


def register_after_commit(session: AsyncSession, callback: AfterCommitCallback) -> None:
    """
    Queue a callback to run once the session's transaction is committed.

    :param session: session whose commit the callback waits for.
    :param callback: zero-argument coroutine function, e.g. a job dispatch.
    """
    session.info.setdefault(_INFO_KEY, []).append(callback)


async def run_after_commit(session: AsyncSession) -> None:
    """
    Run and clear the callbacks queued on the session.

    Composition roots call this right after a successful commit. A failing
    callback is logged and does not stop the others: the data is committed.

    :param session: session that has just been committed.
    """
    callbacks: list[AfterCommitCallback] = session.info.pop(_INFO_KEY, [])
    for callback in callbacks:
        try:
            await callback()
        except Exception:
            logger.exception("after-commit callback failed")

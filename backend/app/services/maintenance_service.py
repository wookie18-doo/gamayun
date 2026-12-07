from datetime import UTC, datetime, timedelta
from functools import partial

from loguru import logger
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.book_query import BookQuery
from app.dal.invite_query import InviteQuery
from app.dal.tick_query import TickQuery
from app.libs.jobs.dispatcher import JobDispatcher
from app.libs.storage.protocol import Storage
from app.services.actor import Actor
from app.services.after_commit import register_after_commit
from app.services.errors import PermissionDenied

IMPORT_JOB = "content.import_book"


class MaintenanceService:
    """Periodic housekeeping: old files, stale invites, stuck imports."""

    def __init__(
        self, session: AsyncSession, storage: Storage, jobs: JobDispatcher
    ) -> None:
        self.session = session
        self.storage = storage
        self.jobs = jobs
        self.ticks = TickQuery(session)
        self.invites = InviteQuery(session)
        self.books = BookQuery(session)

    async def cleanup_files(self, actor: Actor, retention_days: int) -> int:
        """
        Delete photos and recordings older than the retention time.

        Transcripts stay. The row keeps its place with an empty storage key.

        :param actor: the system actor.
        :param retention_days: how many days files are kept.
        :raises PermissionDenied: if the actor is not the system.
        :return: number of files removed.
        """
        self._require_system(actor)
        removed = 0
        for file in await self.ticks.expired_files(timedelta(days=retention_days)):
            try:
                await self.storage.delete(file.storage_key)
            except Exception:
                logger.exception("cannot delete file {}", file.storage_key)
                continue
            file.storage_key = ""
            removed += 1
        await self.session.flush()
        return removed

    async def expire_invites(self, actor: Actor) -> int:
        """
        Delete invites that expired without being used.

        :param actor: the system actor.
        :raises PermissionDenied: if the actor is not the system.
        :return: number of deleted invites.
        """
        self._require_system(actor)
        return await self.invites.delete_unused_expired(datetime.now(UTC))

    async def requeue_imports(self, actor: Actor, older_than: timedelta) -> int:
        """
        Start imports again that stopped moving; the import is idempotent.

        :param actor: the system actor.
        :param older_than: time without progress after which a book is stuck.
        :raises PermissionDenied: if the actor is not the system.
        :return: number of books queued again.
        """
        self._require_system(actor)
        books = await self.books.stuck_imports(older_than)
        for book in books:
            register_after_commit(
                self.session, partial(self.jobs.dispatch, IMPORT_JOB, str(book.id))
            )
        return len(books)

    @staticmethod
    def _require_system(actor: Actor) -> None:
        if not actor.is_system:
            raise PermissionDenied("only the system may do this")


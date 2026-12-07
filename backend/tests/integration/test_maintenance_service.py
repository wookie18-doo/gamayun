from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.checking_query import CheckingQuery
from app.dal.user_query import UserQuery
from app.db.sql.models.enums import BookStatus
from app.db.sql.models.family import Invite
from app.services.actor import Actor
from app.services.after_commit import run_after_commit
from app.services.checking.submission_service import SubmissionService
from app.services.errors import PermissionDenied
from app.services.maintenance_service import IMPORT_JOB, MaintenanceService
from tests.fakes import FakeJobDispatcher, FakeStorage
from tests.integration.checking_helpers import (
    PHOTO_FILE,
    child_with_week,
    submit_input,
)
from tests.integration.content_factories import make_book
from tests.integration.family_factories import actor_for, make_family, make_invite


def _service(
    session: AsyncSession, storage: FakeStorage | None = None
) -> tuple[MaintenanceService, FakeJobDispatcher]:
    jobs = FakeJobDispatcher()
    return MaintenanceService(session, storage or FakeStorage(), jobs), jobs


async def test_cleanup_removes_old_files_but_keeps_transcripts(
    dbsession: AsyncSession,
) -> None:
    """Files past retention are deleted from storage and their rows blanked."""
    fam, assignments = await child_with_week(dbsession, [("math", "numeric")])
    storage = FakeStorage()
    await storage.put(PHOTO_FILE.storage_key, b"jpg", "image/jpeg")
    submission = await SubmissionService(dbsession, FakeJobDispatcher()).submit(
        actor_for(fam.child), submit_input(*assignments)
    )
    [file] = await CheckingQuery(dbsession).files(submission.id)
    file.transcript = "kept"
    service, _ = _service(dbsession, storage)
    assert await service.cleanup_files(Actor.system(), 90) == 0
    assert await storage.exists(PHOTO_FILE.storage_key)
    assert await service.cleanup_files(Actor.system(), -1) == 1
    assert not await storage.exists(PHOTO_FILE.storage_key)
    assert file.storage_key == ""
    assert file.transcript == "kept"
    assert await service.cleanup_files(Actor.system(), -1) == 0


async def test_expired_unused_invites_are_deleted(dbsession: AsyncSession) -> None:
    """Only expired, unused invites go."""
    fam = await make_family(dbsession)
    role_id = await UserQuery(dbsession).get_role_id("parent")
    old = make_invite(
        fam.family.id,
        role_id,
        fam.owner.id,
        expires_at=datetime.now(UTC) - timedelta(hours=1),
    )
    fresh = make_invite(fam.family.id, role_id, fam.owner.id)
    dbsession.add_all([old, fresh])
    await dbsession.flush()
    service, _ = _service(dbsession)
    assert await service.expire_invites(Actor.system()) == 1
    left = (await dbsession.exec(select(Invite.id))).all()
    assert list(left) == [fresh.id]


async def test_stuck_imports_are_queued_again_after_commit(
    dbsession: AsyncSession,
) -> None:
    """Books still uploading or importing are re-queued; ready ones are not."""
    fam = await make_family(dbsession)
    stuck = await make_book(dbsession, fam.family.id, status=BookStatus.IMPORTING)
    await make_book(dbsession, fam.family.id, status=BookStatus.READY)
    service, jobs = _service(dbsession)
    assert await service.requeue_imports(Actor.system(), timedelta(seconds=-5)) == 1
    assert jobs.calls == []
    await run_after_commit(dbsession)
    assert jobs.calls == [(IMPORT_JOB, (str(stuck.id),), {})]
    assert await service.requeue_imports(Actor.system(), timedelta(days=1)) == 0


async def test_only_the_system_may_run_maintenance(dbsession: AsyncSession) -> None:
    """A parent is refused by every method."""
    fam = await make_family(dbsession)
    service, _ = _service(dbsession)
    parent = actor_for(fam.parent)
    with pytest.raises(PermissionDenied):
        await service.cleanup_files(parent, 1)
    with pytest.raises(PermissionDenied):
        await service.expire_invites(parent)
    with pytest.raises(PermissionDenied):
        await service.requeue_imports(parent, timedelta(minutes=1))

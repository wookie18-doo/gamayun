import uuid
from datetime import datetime, timedelta

import pytest
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.checking_query import CheckingQuery
from app.db.sql.models.enums import (
    AssignmentStatus,
    ParentGrade,
    SubmissionKind,
    VerdictResult,
    VerdictSource,
)
from app.db.sql.models.progress import SkillLevel
from app.db.sql.models.submission import Verdict
from app.services.actor import Actor
from app.services.after_commit import run_after_commit
from app.services.checking.review_service import ReviewService
from app.services.checking.submission_service import CHECK_JOB, SubmissionService
from app.services.dto.checking import FileRef, ResultInput, SubmitInput
from app.services.errors import (
    ConflictError,
    NotFoundError,
    PermissionDenied,
    ValidationError,
)
from tests.fakes import FakeJobDispatcher, FakeLLM, FakeReviewNotifier, FakeStorage
from tests.integration.checking_helpers import (
    PHOTO_FILE,
    check_service,
    child_with_week,
    submit_input,
    topic_id,
    vision,
)
from tests.integration.family_factories import actor_for, make_family

MATH = ("math", "numeric")
COPYBOOK = ("copybook", "letter")
async def _submitted(
    session: AsyncSession, specs: list[tuple[str, str]], **fields: object
):  # noqa: ANN202
    fam, assignments = await child_with_week(session, specs, **fields)
    jobs = FakeJobDispatcher()
    service = SubmissionService(session, jobs)
    dto = await service.submit(actor_for(fam.child), submit_input(*assignments))
    return fam, assignments, dto, jobs


async def test_submit_marks_tasks_and_queues_the_check(
    dbsession: AsyncSession,
) -> None:
    """A submission moves tasks to submitted; the job runs only after commit."""
    fam, assignments = await child_with_week(dbsession, [MATH, MATH])
    jobs = FakeJobDispatcher()
    dto = await SubmissionService(dbsession, jobs).submit(
        actor_for(fam.child), submit_input(*assignments, *assignments)
    )
    assert dto.assignment_ids == [item.id for item in assignments]
    assert all(item.status == AssignmentStatus.SUBMITTED for item in assignments)
    assert jobs.calls == []
    await run_after_commit(dbsession)
    assert jobs.calls == [(CHECK_JOB, (str(dto.id),), {})]


async def test_submit_rejects_foreign_repeated_and_wrong_kind(
    dbsession: AsyncSession,
) -> None:
    """Other children's tasks, finished tasks and wrong kinds are refused."""
    fam, assignments = await child_with_week(dbsession, [MATH, MATH])
    other = await make_family(dbsession)
    service = SubmissionService(dbsession, FakeJobDispatcher())
    with pytest.raises(NotFoundError):
        await service.submit(actor_for(other.child), submit_input(assignments[0]))
    with pytest.raises(ValidationError, match="photo"):
        await service.submit(
            actor_for(fam.child),
            SubmitInput(
                assignment_ids=[assignments[0].id],
                files=[FileRef(storage_key="v.ogg", mime="audio/ogg")],
                kind=SubmissionKind.VOICE,
            ),
        )
    with pytest.raises(ValidationError, match="image/"):
        await service.submit(
            actor_for(fam.child),
            SubmitInput(
                assignment_ids=[assignments[0].id],
                files=[FileRef(storage_key="x", mime="audio/ogg")],
                kind=SubmissionKind.PHOTO,
            ),
        )
    await service.submit(actor_for(fam.child), submit_input(assignments[0]))
    with pytest.raises(ConflictError):
        await service.submit(actor_for(fam.child), submit_input(assignments[0]))
    with pytest.raises(PermissionDenied):
        await service.submit(actor_for(fam.parent), submit_input(assignments[1]))


async def test_ai_check_writes_verdicts_and_hands_over(dbsession: AsyncSession) -> None:
    """One vision call checks both tasks; the parent gets them with AI hints."""
    fam, assignments, dto, _ = await _submitted(dbsession, [MATH, MATH])
    llm = FakeLLM()
    llm.queue(
        "check.submission",
        vision(
            (assignments[0].id, True, "4", 0.95),
            (assignments[1].id, True, "5", 0.9),
        ),
    )
    storage = FakeStorage()
    await storage.put(PHOTO_FILE.storage_key, b"jpg", "image/jpeg")
    notifier = FakeReviewNotifier()
    await check_service(dbsession, llm, storage, notifier).run(Actor.system(), dto.id)
    assert len([c for c in llm.calls if c["purpose"] == "check.submission"]) == 1
    assert llm.calls[0]["images"] == [b"jpg"]
    verdicts = {
        item.assignment_id: item
        for item in (await dbsession.exec(select(Verdict))).all()
    }
    assert verdicts[assignments[0].id].result == VerdictResult.CORRECT
    assert verdicts[assignments[1].id].result == VerdictResult.INCORRECT
    assert verdicts[assignments[0].id].source == VerdictSource.AI
    assert verdicts[assignments[0].id].is_final is False
    assert verdicts[assignments[0].id].confidence == 0.95
    assert verdicts[assignments[1].id].details["extracted_answer"] == "5"
    assert all(a.status == AssignmentStatus.AWAITING_PARENT for a in assignments)
    await run_after_commit(dbsession)
    assert notifier.events == [("awaiting", dto.id)]


async def test_unreadable_photo_goes_to_the_parent_as_unhandled(
    dbsession: AsyncSession,
) -> None:
    """The child is never asked to resend: the parent sees what the AI could not read."""
    fam, assignments, dto, _ = await _submitted(dbsession, [MATH, MATH])
    llm = FakeLLM()
    llm.queue(
        "check.submission", vision((assignments[0].id, False, None, 0.2))
    )
    storage = FakeStorage()
    await storage.put(PHOTO_FILE.storage_key, b"jpg", "image/jpeg")
    notifier = FakeReviewNotifier()
    await check_service(dbsession, llm, storage, notifier).run(Actor.system(), dto.id)
    assert [a.status for a in assignments] == [AssignmentStatus.AWAITING_PARENT] * 2
    verdicts = {
        item.assignment_id: item
        for item in (await dbsession.exec(select(Verdict))).all()
    }
    for assignment in assignments:
        verdict = verdicts[assignment.id]
        assert verdict.result == VerdictResult.UNREADABLE
        assert verdict.source == VerdictSource.AI
        assert verdict.is_final is False
        assert verdict.details["reason"] == "unreadable"
    await run_after_commit(dbsession)
    assert notifier.events == [("awaiting", dto.id)]


async def test_an_unreadable_task_cannot_be_confirmed_with_the_ai(
    dbsession: AsyncSession,
) -> None:
    """Unhandled tasks need the parent's own result and stand out in the queue."""
    fam, assignments, dto, _ = await _submitted(dbsession, [MATH])
    llm = FakeLLM()
    llm.queue("check.submission", vision((assignments[0].id, False, None, 0.9)))
    storage = FakeStorage()
    await storage.put(PHOTO_FILE.storage_key, b"jpg", "image/jpeg")
    await check_service(dbsession, llm, storage).run(Actor.system(), dto.id)
    service = ReviewService(dbsession)

    queue = await service.queue(actor_for(fam.parent))
    with pytest.raises(ValidationError):
        await service.confirm_ai(actor_for(fam.parent), [assignments[0].id])
    decided = await service.set_result(
        actor_for(fam.parent),
        assignments[0].id,
        ResultInput(result=VerdictResult.DONE),
    )

    assert queue[0].needs_attention is True
    assert queue[0].ai is not None
    assert queue[0].ai.result == VerdictResult.UNREADABLE
    assert decided.status == AssignmentStatus.DONE


async def test_parent_only_tasks_skip_the_ai(dbsession: AsyncSession) -> None:
    """Copybook work goes straight to the parent; no LLM call is made."""
    fam, assignments, dto, _ = await _submitted(dbsession, [COPYBOOK])
    llm = FakeLLM()
    await check_service(dbsession, llm, FakeStorage()).run(Actor.system(), dto.id)
    assert llm.calls == []
    assert assignments[0].status == AssignmentStatus.AWAITING_PARENT
    assert (await dbsession.exec(select(Verdict))).all() == []


async def test_check_runs_once_and_only_for_the_system(dbsession: AsyncSession) -> None:
    """A second run changes nothing; a parent cannot run the check."""
    fam, assignments, dto, _ = await _submitted(dbsession, [COPYBOOK])
    service = check_service(dbsession, FakeLLM(), FakeStorage())
    with pytest.raises(PermissionDenied):
        await service.run(actor_for(fam.parent), dto.id)
    await service.run(Actor.system(), dto.id)
    await service.run(Actor.system(), dto.id)
    assert assignments[0].status == AssignmentStatus.AWAITING_PARENT


async def test_rescue_hands_stuck_tasks_to_the_parent(dbsession: AsyncSession) -> None:
    """Tasks the AI never checked are handed to the parent."""
    fam, assignments, dto, _ = await _submitted(dbsession, [MATH])
    service = check_service(dbsession, FakeLLM(), FakeStorage(), FakeReviewNotifier())
    assert await service.rescue_stuck(Actor.system(), timedelta(days=1)) == 0
    assert await service.rescue_stuck(Actor.system(), timedelta(seconds=-5)) == 1
    assert assignments[0].status == AssignmentStatus.AWAITING_PARENT


async def test_a_rescued_ai_task_is_marked_as_not_handled(
    dbsession: AsyncSession,
) -> None:
    """When the AI never ran, the parent is told so instead of seeing a blank."""
    fam, assignments, dto, _ = await _submitted(dbsession, [MATH, COPYBOOK])
    service = check_service(dbsession, FakeLLM(), FakeStorage(), FakeReviewNotifier())

    assert await service.rescue_stuck(Actor.system(), timedelta(seconds=-5)) == 2

    verdicts = (await dbsession.exec(select(Verdict))).all()
    assert [v.assignment_id for v in verdicts] == [assignments[0].id]
    assert verdicts[0].result == VerdictResult.NEEDS_PARENT
    assert verdicts[0].source == VerdictSource.AI
    assert verdicts[0].details["reason"] == "ai_not_available"
    queue = await ReviewService(dbsession).queue(actor_for(fam.parent))
    assert {item.assignment_id for item in queue} == {a.id for a in assignments}


async def _awaiting(
    session: AsyncSession, specs: list[tuple[str, str]], rows: list[tuple[bool, str, float]], **fields: object
):  # noqa: ANN202
    fam, assignments, dto, _ = await _submitted(session, specs, **fields)
    llm = FakeLLM()
    llm.queue(
        "check.submission",
        vision(
            *[
                (assignment.id, True, answer, confidence)
                for assignment, (_, answer, confidence) in zip(
                    assignments, rows, strict=False
                )
            ]
        ),
    )
    storage = FakeStorage()
    await storage.put(PHOTO_FILE.storage_key, b"jpg", "image/jpeg")
    await check_service(session, llm, storage).run(Actor.system(), dto.id)
    return fam, assignments, dto


async def test_queue_shows_doubtful_tasks_first(dbsession: AsyncSession) -> None:
    """Low confidence and wrong answers come first, with files and AI hints."""
    fam, assignments, dto = await _awaiting(
        dbsession, [MATH, MATH], [(True, "4", 0.99), (True, "9", 0.99)]
    )
    queue = await ReviewService(dbsession).queue(actor_for(fam.parent))
    assert [item.assignment_id for item in queue] == [
        assignments[1].id,
        assignments[0].id,
    ]
    assert queue[0].needs_attention is True
    assert queue[1].needs_attention is False
    assert queue[0].ai is not None
    assert queue[0].ai.result == VerdictResult.INCORRECT
    assert queue[0].file_keys == [PHOTO_FILE.storage_key]
    assert queue[0].kind == SubmissionKind.PHOTO
    assert queue[0].exercise.answer == {"value": "4"}
    assert queue[0].child_name == "A"
    alone = await ReviewService(dbsession).queue(actor_for(fam.parent), fam.child.id)
    assert len(alone) == 2


async def test_confirm_ai_decides_in_a_batch(dbsession: AsyncSession) -> None:
    """Confirming turns correct into done, incorrect into not done; levels move."""
    topic = await topic_id(dbsession)
    fam, assignments, _ = await _awaiting(
        dbsession,
        [MATH, MATH],
        [(True, "4", 0.99), (True, "9", 0.99)],
        topic_id=topic,
    )
    notifier = FakeReviewNotifier()
    results = await ReviewService(dbsession, notifier=notifier).confirm_ai(
        actor_for(fam.parent), [item.id for item in assignments]
    )
    assert [item.status for item in results] == [
        AssignmentStatus.DONE,
        AssignmentStatus.NOT_DONE,
    ]
    assert all(item.verdict.is_final for item in results)
    assert all(item.verdict.source == VerdictSource.PARENT for item in results)
    skill = (await dbsession.exec(select(SkillLevel))).one()
    assert (skill.attempts, skill.correct, skill.level) == (2, 1, 3)
    await run_after_commit(dbsession)
    assert notifier.events == [("result", [item.id for item in assignments])]


async def test_confirm_ai_needs_a_usable_verdict(dbsession: AsyncSession) -> None:
    """A task without an AI verdict stops the whole batch and changes nothing."""
    fam, assignments, dto, _ = await _submitted(dbsession, [COPYBOOK])
    await check_service(dbsession, FakeLLM(), FakeStorage()).run(Actor.system(), dto.id)
    with pytest.raises(ValidationError, match="confirmable"):
        await ReviewService(dbsession).confirm_ai(
            actor_for(fam.parent), [assignments[0].id]
        )
    assert assignments[0].status == AssignmentStatus.AWAITING_PARENT


async def test_set_result_with_grade_and_correction(dbsession: AsyncSession) -> None:
    """The parent grades a copybook task and later corrects the result."""
    topic = await topic_id(dbsession, "copybook")
    fam, assignments, dto, _ = await _submitted(
        dbsession, [COPYBOOK], topic_id=topic
    )
    await check_service(dbsession, FakeLLM(), FakeStorage()).run(Actor.system(), dto.id)
    service = ReviewService(dbsession)
    parent = actor_for(fam.parent)
    first = await service.set_result(
        parent,
        assignments[0].id,
        ResultInput(
            result=VerdictResult.DONE, grade=ParentGrade.GOOD, comment="well done"
        ),
    )
    assert first.status == AssignmentStatus.DONE
    assert first.verdict.grade == ParentGrade.GOOD
    second = await service.set_result(
        parent, assignments[0].id, ResultInput(result=VerdictResult.NOT_DONE)
    )
    assert second.status == AssignmentStatus.NOT_DONE
    finals = [
        item
        for item in (await dbsession.exec(select(Verdict))).all()
        if item.is_final
    ]
    assert [item.id for item in finals] == [second.verdict.id]
    skill = (await dbsession.exec(select(SkillLevel))).one()
    assert (skill.attempts, skill.correct, skill.level) == (1, 0, 2)
    assert await CheckingQuery(dbsession).final_verdict(assignments[0].id) is not None


async def test_review_roles_and_guards(dbsession: AsyncSession) -> None:
    """Children cannot review, other families see 404, only handed-in tasks count."""
    fam, assignments, dto, _ = await _submitted(dbsession, [COPYBOOK])
    other = await make_family(dbsession)
    service = ReviewService(dbsession)
    with pytest.raises(ConflictError):
        await service.set_result(
            actor_for(fam.parent), assignments[0].id, ResultInput(result=VerdictResult.DONE)
        )
    await check_service(dbsession, FakeLLM(), FakeStorage()).run(Actor.system(), dto.id)
    with pytest.raises(PermissionDenied):
        await service.set_result(
            actor_for(fam.child), assignments[0].id, ResultInput(result=VerdictResult.DONE)
        )
    with pytest.raises(NotFoundError):
        await service.set_result(
            actor_for(other.parent), assignments[0].id, ResultInput(result=VerdictResult.DONE)
        )
    with pytest.raises(ValidationError):
        await service.set_result(
            actor_for(fam.parent),
            assignments[0].id,
            ResultInput(result=VerdictResult.CORRECT),
        )
    assert await service.queue(actor_for(other.parent)) == []


async def test_a_task_handed_in_again_belongs_to_the_newer_submission(
    dbsession: AsyncSession,
) -> None:
    """An old check job or the rescue job must not judge work handed in again."""
    fam, assignments = await child_with_week(dbsession, [MATH])
    service = SubmissionService(dbsession, FakeJobDispatcher())
    actor = actor_for(fam.child)
    first = await service.submit(actor, submit_input(*assignments))
    storage = FakeStorage()
    await storage.put(PHOTO_FILE.storage_key, b"jpg", "image/jpeg")
    # Nothing in the flow sends a task back to the child now; force the state
    assignments[0].status = AssignmentStatus.ISSUED
    await dbsession.flush()
    second = await service.submit(actor, submit_input(*assignments))
    old = await CheckingQuery(dbsession).get(first.id)
    assert old is not None
    old.created_at = datetime(2020, 1, 1)
    await dbsession.flush()
    silent = FakeLLM()
    await check_service(dbsession, silent, storage).run(Actor.system(), first.id)
    assert silent.calls == []
    assert assignments[0].status == AssignmentStatus.SUBMITTED
    rescuer = check_service(dbsession, FakeLLM(), storage)
    assert await rescuer.rescue_stuck(Actor.system(), timedelta(seconds=-5)) == 1
    assert assignments[0].status == AssignmentStatus.AWAITING_PARENT
    assert second.id != first.id


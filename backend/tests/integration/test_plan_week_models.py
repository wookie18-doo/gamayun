from datetime import date
from typing import Any

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.sql.models.book import Book
from app.db.sql.models.catalog import Subject, TaskType, Topic
from app.db.sql.models.enums import (
    AssignmentStatus,
    ExerciseOrigin,
    Grade,
    Language,
    ParentGrade,
    SubmissionKind,
    VerdictResult,
    VerdictSource,
    WeekStatus,
)
from app.db.sql.models.exercise import Exercise
from app.db.sql.models.family import Family
from app.db.sql.models.plan import PlanBookExclusion, PlanLanguage, PlanShare
from app.db.sql.models.progress import SkillLevel
from app.db.sql.models.submission import (
    Submission,
    SubmissionFile,
    SubmissionItem,
    Verdict,
)
from app.db.sql.models.users import User
from app.db.sql.models.week import Assignment, Week
from tests.integration.family_factories import FamilyFixture, make_family

_MONDAY = date(2026, 11, 30)


async def _subject_id(session: AsyncSession, code: str = "math") -> int:
    result = await session.exec(select(Subject.id).where(Subject.code == code))
    value = result.one()
    assert value is not None
    return value


async def _task_type_id(session: AsyncSession) -> int:
    result = await session.exec(select(TaskType.id).where(TaskType.code == "numeric"))
    value = result.one()
    assert value is not None
    return value


async def _topic_id(session: AsyncSession) -> int:
    result = await session.exec(select(Topic.id).limit(1))
    value = result.one()
    assert value is not None
    return value


async def _make_exercise(session: AsyncSession) -> Exercise:
    exercise = Exercise(
        subject_id=await _subject_id(session),
        task_type_id=await _task_type_id(session),
        grade=Grade.G2,
        language=Language.RU,
        origin=ExerciseOrigin.BOOK,
        body={"text": "2 + 2 = ?"},
    )
    session.add(exercise)
    await session.flush()
    return exercise


async def _make_week(
    session: AsyncSession, fixture: FamilyFixture, **overrides: Any
) -> Week:
    values: dict[str, Any] = {
        "family_id": fixture.family.id,
        "child_id": fixture.child.id,
        "starts_on": _MONDAY,
    }
    values.update(overrides)
    week = Week(**values)
    session.add(week)
    await session.flush()
    return week


async def _make_assignment(
    session: AsyncSession, week: Week, exercise: Exercise, **overrides: Any
) -> Assignment:
    values: dict[str, Any] = {
        "week_id": week.id,
        "child_id": week.child_id,
        "exercise_id": exercise.id,
        "subject_id": exercise.subject_id,
        "task_type_id": exercise.task_type_id,
        "position": 1,
    }
    values.update(overrides)
    assignment = Assignment(**values)
    session.add(assignment)
    await session.flush()
    return assignment


async def _count(session: AsyncSession, model: Any) -> int:
    result = await session.exec(select(func.count()).select_from(model))
    return result.one()


async def test_week_unique_per_child_and_start(dbsession: AsyncSession) -> None:
    """A child cannot have two weeks starting on the same date."""
    fixture = await make_family(dbsession)
    await _make_week(dbsession, fixture)
    with pytest.raises(IntegrityError):
        async with dbsession.begin_nested():
            await _make_week(dbsession, fixture)


async def test_week_defaults_to_draft(dbsession: AsyncSession) -> None:
    """A new week is a draft without send times."""
    fixture = await make_family(dbsession)
    week = await _make_week(dbsession, fixture)
    await dbsession.refresh(week)
    assert week.status == WeekStatus.DRAFT
    assert week.send_at is None
    assert week.approved_by is None


async def test_assignment_defaults(dbsession: AsyncSession) -> None:
    """A new assignment is an unlocked draft."""
    fixture = await make_family(dbsession)
    week = await _make_week(dbsession, fixture)
    assignment = await _make_assignment(
        dbsession, week, await _make_exercise(dbsession)
    )
    await dbsession.refresh(assignment)
    assert assignment.status == AssignmentStatus.DRAFT
    assert assignment.locked is False
    assert assignment.carried_from_id is None


async def test_assignment_unique_exercise_per_week(dbsession: AsyncSession) -> None:
    """One exercise cannot be in the same week twice."""
    fixture = await make_family(dbsession)
    week = await _make_week(dbsession, fixture)
    exercise = await _make_exercise(dbsession)
    await _make_assignment(dbsession, week, exercise)
    with pytest.raises(IntegrityError):
        async with dbsession.begin_nested():
            await _make_assignment(dbsession, week, exercise, position=2)


async def test_plan_share_unique_with_task_type(dbsession: AsyncSession) -> None:
    """(child, subject, task type) is unique."""
    fixture = await make_family(dbsession)
    subject_id = await _subject_id(dbsession)
    task_type_id = await _task_type_id(dbsession)
    dbsession.add(
        PlanShare(
            child_id=fixture.child.id,
            subject_id=subject_id,
            task_type_id=task_type_id,
            percent=50,
        )
    )
    await dbsession.flush()
    with pytest.raises(IntegrityError):
        async with dbsession.begin_nested():
            dbsession.add(
                PlanShare(
                    child_id=fixture.child.id,
                    subject_id=subject_id,
                    task_type_id=task_type_id,
                    percent=10,
                )
            )
            await dbsession.flush()


async def test_plan_share_unique_with_null_task_type(dbsession: AsyncSession) -> None:
    """A subject-wide share (NULL task type) is unique per child and subject."""
    fixture = await make_family(dbsession)
    subject_id = await _subject_id(dbsession)
    dbsession.add(
        PlanShare(child_id=fixture.child.id, subject_id=subject_id, percent=50)
    )
    await dbsession.flush()
    with pytest.raises(IntegrityError):
        async with dbsession.begin_nested():
            dbsession.add(
                PlanShare(child_id=fixture.child.id, subject_id=subject_id, percent=5)
            )
            await dbsession.flush()


async def test_plan_share_null_task_type_allowed_for_other_subject(
    dbsession: AsyncSession,
) -> None:
    """The partial unique index does not block other subjects or typed rows."""
    fixture = await make_family(dbsession)
    math_id = await _subject_id(dbsession)
    spelling_id = await _subject_id(dbsession, "spelling")
    dbsession.add(PlanShare(child_id=fixture.child.id, subject_id=math_id, percent=50))
    dbsession.add(
        PlanShare(child_id=fixture.child.id, subject_id=spelling_id, percent=30)
    )
    dbsession.add(
        PlanShare(
            child_id=fixture.child.id,
            subject_id=math_id,
            task_type_id=await _task_type_id(dbsession),
            percent=20,
            grade=Grade.G3,
            olympiad_percent=70,
        )
    )
    await dbsession.flush()
    assert await _count(dbsession, PlanShare) == 3


async def test_plan_language_unique(dbsession: AsyncSession) -> None:
    """(child, subject, language) is unique."""
    fixture = await make_family(dbsession)
    subject_id = await _subject_id(dbsession)
    dbsession.add(
        PlanLanguage(
            child_id=fixture.child.id,
            subject_id=subject_id,
            language=Language.RU,
            percent=60,
        )
    )
    await dbsession.flush()
    with pytest.raises(IntegrityError):
        async with dbsession.begin_nested():
            dbsession.add(
                PlanLanguage(
                    child_id=fixture.child.id,
                    subject_id=subject_id,
                    language=Language.RU,
                    percent=40,
                )
            )
            await dbsession.flush()


async def test_plan_book_exclusion_primary_key(dbsession: AsyncSession) -> None:
    """A book can be excluded once per child."""
    fixture = await make_family(dbsession)
    book = Book(
        family_id=fixture.family.id,
        title="Workbook",
        subject_id=await _subject_id(dbsession),
        grade=Grade.G2,
        language=Language.RU,
        file_key="books/a.pdf",
    )
    dbsession.add(book)
    await dbsession.flush()
    dbsession.add(PlanBookExclusion(child_id=fixture.child.id, book_id=book.id))
    await dbsession.flush()
    with pytest.raises(IntegrityError):
        async with dbsession.begin_nested():
            dbsession.add(PlanBookExclusion(child_id=fixture.child.id, book_id=book.id))
            await dbsession.flush()


async def test_submission_item_unique_pair(dbsession: AsyncSession) -> None:
    """An assignment is linked to a submission once."""
    fixture = await make_family(dbsession)
    week = await _make_week(dbsession, fixture)
    assignment = await _make_assignment(
        dbsession, week, await _make_exercise(dbsession)
    )
    submission = Submission(
        family_id=fixture.family.id,
        child_id=fixture.child.id,
        kind=SubmissionKind.PHOTO,
        tg_message_id=2**40,
    )
    dbsession.add(submission)
    await dbsession.flush()
    dbsession.add(
        SubmissionItem(submission_id=submission.id, assignment_id=assignment.id)
    )
    await dbsession.flush()
    with pytest.raises(IntegrityError):
        async with dbsession.begin_nested():
            dbsession.add(
                SubmissionItem(submission_id=submission.id, assignment_id=assignment.id)
            )
            await dbsession.flush()


async def test_verdict_jsonb_round_trip(dbsession: AsyncSession) -> None:
    """Verdict details survive a database round trip."""
    fixture = await make_family(dbsession)
    week = await _make_week(dbsession, fixture)
    assignment = await _make_assignment(
        dbsession, week, await _make_exercise(dbsession)
    )
    details = {"readable": True, "coverage": [0.5, 1.0], "nested": {"a": None}}
    verdict = Verdict(
        assignment_id=assignment.id,
        source=VerdictSource.PARENT,
        result=VerdictResult.DONE,
        grade=ParentGrade.GOOD,
        confidence=0.75,
        is_final=True,
        created_by=fixture.parent.id,
        comment="well done",
        details=details,
    )
    dbsession.add(verdict)
    await dbsession.flush()
    dbsession.expire(verdict)
    loaded = (await dbsession.exec(select(Verdict))).one()
    assert loaded.details == details
    assert loaded.grade == ParentGrade.GOOD
    assert loaded.confidence == 0.75
    assert loaded.is_final is True


async def test_verdict_defaults(dbsession: AsyncSession) -> None:
    """An AI verdict is not final and has empty details by default."""
    fixture = await make_family(dbsession)
    week = await _make_week(dbsession, fixture)
    assignment = await _make_assignment(
        dbsession, week, await _make_exercise(dbsession)
    )
    dbsession.add(
        Verdict(
            assignment_id=assignment.id,
            source=VerdictSource.AI,
            result=VerdictResult.CORRECT,
        )
    )
    await dbsession.flush()
    loaded = (await dbsession.exec(select(Verdict))).one()
    assert loaded.is_final is False
    assert loaded.details == {}
    assert loaded.created_by is None


async def test_removing_user_keeps_verdict_and_week(dbsession: AsyncSession) -> None:
    """Deleting the approver or verdict author nulls the audit fields."""
    fixture = await make_family(dbsession)
    week = await _make_week(
        dbsession, fixture, approved_by=fixture.parent.id, status=WeekStatus.SENT
    )
    assignment = await _make_assignment(
        dbsession, week, await _make_exercise(dbsession)
    )
    verdict = Verdict(
        assignment_id=assignment.id,
        source=VerdictSource.PARENT,
        result=VerdictResult.NOT_DONE,
        created_by=fixture.parent.id,
    )
    dbsession.add(verdict)
    await dbsession.flush()
    await dbsession.exec(delete(User).where(User.id == fixture.parent.id))  # type: ignore[call-overload]
    await dbsession.refresh(week)
    await dbsession.refresh(verdict)
    assert week.approved_by is None
    assert verdict.created_by is None


async def test_skill_level_unique_and_defaults(dbsession: AsyncSession) -> None:
    """(child, topic) is unique; counters start at level 1, zero attempts."""
    fixture = await make_family(dbsession)
    topic_id = await _topic_id(dbsession)
    skill = SkillLevel(child_id=fixture.child.id, topic_id=topic_id)
    dbsession.add(skill)
    await dbsession.flush()
    await dbsession.refresh(skill)
    assert (skill.level, skill.attempts, skill.correct) == (1, 0, 0)
    with pytest.raises(IntegrityError):
        async with dbsession.begin_nested():
            dbsession.add(SkillLevel(child_id=fixture.child.id, topic_id=topic_id))
            await dbsession.flush()


async def test_deleting_family_cascades_everything(dbsession: AsyncSession) -> None:
    """Hard-deleting users and the family leaves no plan or week rows."""
    fixture = await make_family(dbsession)
    child_id = fixture.child.id
    subject_id = await _subject_id(dbsession)
    exercise = await _make_exercise(dbsession)
    dbsession.add(PlanShare(child_id=child_id, subject_id=subject_id, percent=100))
    dbsession.add(
        PlanLanguage(
            child_id=child_id,
            subject_id=subject_id,
            language=Language.SL,
            percent=100,
        )
    )
    dbsession.add(SkillLevel(child_id=child_id, topic_id=await _topic_id(dbsession)))
    week = await _make_week(dbsession, fixture)
    assignment = await _make_assignment(dbsession, week, exercise)
    submission = Submission(
        family_id=fixture.family.id, child_id=child_id, kind=SubmissionKind.PHOTO
    )
    dbsession.add(submission)
    await dbsession.flush()
    dbsession.add(
        SubmissionFile(
            submission_id=submission.id, storage_key="s/1.jpg", mime="image/jpeg"
        )
    )
    dbsession.add(
        SubmissionItem(submission_id=submission.id, assignment_id=assignment.id)
    )
    dbsession.add(
        Verdict(
            assignment_id=assignment.id,
            submission_id=submission.id,
            source=VerdictSource.AI,
            result=VerdictResult.CORRECT,
        )
    )
    await dbsession.flush()

    # FamilyService.delete removes users first; user.family_id is not cascading
    await dbsession.exec(delete(User).where(User.family_id == fixture.family.id))  # type: ignore[call-overload]
    await dbsession.exec(delete(Family).where(Family.id == fixture.family.id))  # type: ignore[call-overload]

    for model in (
        PlanShare,
        PlanLanguage,
        SkillLevel,
        Week,
        Assignment,
        Submission,
        SubmissionFile,
        SubmissionItem,
        Verdict,
    ):
        assert await _count(dbsession, model) == 0, model.__name__
    assert await _count(dbsession, Exercise) == 1


async def test_deleting_exercise_cascades_to_assignment(
    dbsession: AsyncSession,
) -> None:
    """Removing an exercise removes its assignments and their verdicts."""
    fixture = await make_family(dbsession)
    week = await _make_week(dbsession, fixture)
    exercise = await _make_exercise(dbsession)
    assignment = await _make_assignment(dbsession, week, exercise)
    dbsession.add(
        Verdict(
            assignment_id=assignment.id,
            source=VerdictSource.AI,
            result=VerdictResult.UNREADABLE,
        )
    )
    await dbsession.flush()
    await dbsession.exec(delete(Exercise).where(Exercise.id == exercise.id))  # type: ignore[call-overload]
    assert await _count(dbsession, Assignment) == 0
    assert await _count(dbsession, Verdict) == 0


async def test_carried_from_set_null(dbsession: AsyncSession) -> None:
    """Deleting the source assignment nulls carried_from_id of the copy."""
    fixture = await make_family(dbsession)
    week = await _make_week(dbsession, fixture)
    other = await _make_week(dbsession, fixture, starts_on=date(2026, 12, 7))
    source = await _make_assignment(dbsession, week, await _make_exercise(dbsession))
    copy = await _make_assignment(
        dbsession,
        other,
        await _make_exercise(dbsession),
        carried_from_id=source.id,
        status=AssignmentStatus.APPROVED,
    )
    await dbsession.exec(delete(Assignment).where(Assignment.id == source.id))  # type: ignore[call-overload]
    await dbsession.refresh(copy)
    assert copy.carried_from_id is None
    assert copy.status == AssignmentStatus.APPROVED


def test_enum_values_match_spec() -> None:
    """Week and assignment states match the spec status table."""
    assert [s.value for s in WeekStatus] == ["draft", "scheduled", "sent", "closed"]
    assert {s.value for s in AssignmentStatus} == {
        "draft",
        "approved",
        "issued",
        "submitted",
        "awaiting_parent",
        "done",
        "not_done",
        "carried_over",
    }

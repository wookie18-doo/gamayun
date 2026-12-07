import uuid
from datetime import date
from typing import Any

from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.subject_query import SubjectQuery
from app.dal.week_query import WeekQuery
from app.db.sql.models.enums import (
    AssignmentStatus,
    ExerciseOrigin,
    ExerciseStatus,
    SubmissionKind,
    WeekStatus,
)
from app.db.sql.models.week import Assignment
from app.services.checking.check_service import CheckService
from app.services.checking.schemas import VisionCheckResponse, VisionTaskResult
from app.services.dto.checking import FileRef, SubmitInput
from app.services.subjects.registry import SubjectDeps, build_default_registry
from tests.fakes import FakeLLM, FakeReviewNotifier, FakeStorage
from tests.integration.content_factories import (
    make_exercise,
    subject_id_of,
    task_type_id_of,
)
from tests.integration.family_factories import FamilyFixture
from tests.integration.planning_helpers import make_child_family

MATH_TYPE = "numeric"


async def sent_week(
    session: AsyncSession,
    fam: FamilyFixture,
    specs: list[tuple[str, str]],
    **exercise_fields: Any,
) -> list[Assignment]:
    """
    Insert a sent week whose tasks are issued.

    :param session: session to write with.
    :param fam: the family fixture.
    :param specs: ``(subject_code, task_type_code)`` per task.
    :param exercise_fields: extra exercise fields.
    :return: the issued assignments in order.
    """
    week = await WeekQuery(session).create(
        family_id=fam.family.id,
        child_id=fam.child.id,
        starts_on=date(2026, 11, 23),
        status=WeekStatus.SENT,
    )
    result: list[Assignment] = []
    for position, (subject, task_type) in enumerate(specs):
        subject_id = await subject_id_of(session, subject)
        type_id = await task_type_id_of(session, task_type)
        exercise = await make_exercise(
            session,
            fam.family.id,
            subject_id=subject_id,
            task_type_id=type_id,
            status=ExerciseStatus.APPROVED,
            origin=ExerciseOrigin.BOOK,
            **exercise_fields,
        )
        result.append(
            await WeekQuery(session).assignments.create(
                week_id=week.id,
                child_id=fam.child.id,
                exercise_id=exercise.id,
                subject_id=subject_id,
                task_type_id=type_id,
                position=position,
                status=AssignmentStatus.ISSUED,
            )
        )
    return result


async def child_with_week(
    session: AsyncSession, specs: list[tuple[str, str]], **exercise_fields: Any
) -> tuple[FamilyFixture, list[Assignment]]:
    """
    Insert a family with a child and a sent week of issued tasks.

    :param session: session to write with.
    :param specs: ``(subject_code, task_type_code)`` per task.
    :param exercise_fields: extra exercise fields.
    :return: the family fixture and the assignments.
    """
    fam = await make_child_family(session)
    return fam, await sent_week(session, fam, specs, **exercise_fields)


def check_service(
    session: AsyncSession,
    llm: FakeLLM,
    storage: FakeStorage,
    notifier: FakeReviewNotifier | None = None,
) -> CheckService:
    """
    Build a check service with fakes.

    :param session: session to use.
    :param llm: scripted LLM.
    :param storage: in-memory storage.
    :param notifier: optional recorder.
    :return: the service.
    """
    return CheckService(
        session,
        storage,
        llm,
        build_default_registry(SubjectDeps(llm=llm)),
        notifier=notifier,
    )


async def topic_id(session: AsyncSession, subject: str = "math") -> int:
    """
    Pick any topic of a subject.

    :param session: session to read with.
    :param subject: subject code.
    :return: a topic id.
    """
    subject_id = await subject_id_of(session, subject)
    return next(iter((await SubjectQuery(session).topic_ids(subject_id)).values()))


PHOTO = SubmissionKind.PHOTO

PHOTO_FILE = FileRef(storage_key="photos/a.jpg", mime="image/jpeg")


def submit_input(
    *assignments: Assignment, kind: SubmissionKind = SubmissionKind.PHOTO
) -> SubmitInput:
    """
    Build the submission of a photo for some tasks.

    :param assignments: the tasks handed in.
    :param kind: kind of the submission.
    :return: the input of ``SubmissionService.submit``.
    """
    return SubmitInput(
        assignment_ids=[item.id for item in assignments],
        files=[PHOTO_FILE],
        kind=kind,
    )


def vision(
    *rows: tuple[uuid.UUID, bool, str | None, float | None],
) -> VisionCheckResponse:
    """
    Build a canned vision answer.

    :param rows: ``(assignment_id, readable, answer, confidence)`` per task.
    :return: the structured response of the vision call.
    """
    return VisionCheckResponse(
        results=[
            VisionTaskResult(
                assignment_id=assignment_id,
                readable=readable,
                extracted_answer=answer,
                confidence=confidence,
            )
            for assignment_id, readable, answer, confidence in rows
        ]
    )



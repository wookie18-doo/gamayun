import random
from datetime import UTC, datetime
from typing import Any

from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.sql.models.enums import ExerciseOrigin, ExerciseStatus, Grade, Language
from app.db.sql.models.exercise import Exercise
from app.services.content.exercise_service import ExerciseService
from app.services.dto.plan import PlanDTO, PlanUpdate, SubjectShareDTO, TypeShareDTO
from app.services.planning.plan_service import PlanService
from app.services.planning.week_service import WeekService
from app.services.subjects.registry import SubjectDeps, build_default_registry
from tests.fakes import FakeLLM, FakeStorage
from tests.integration.content_factories import make_exercise
from tests.integration.family_factories import (
    FamilyFixture,
    actor_for,
    make_child_profile,
    make_family,
)

NOW = datetime(2026, 11, 23, 12, 0, tzinfo=UTC)


async def make_child_family(session: AsyncSession, **profile: Any) -> FamilyFixture:
    """
    Insert a family whose child has a study profile.

    :param session: session to write with.
    :param profile: extra profile fields.
    :return: the family fixture.
    """
    fam = await make_family(session)
    session.add(make_child_profile(fam.child.id, language=Language.RU, **profile))
    await session.flush()
    return fam


async def set_math_plan(
    session: AsyncSession, fam: FamilyFixture, total: int = 4
) -> PlanDTO:
    """
    Give the child a plan that is 100% numeric math tasks.

    :param session: session to write with.
    :param fam: the family fixture.
    :param total: tasks per week.
    :return: the stored plan.
    """
    return await PlanService(session).set_plan(
        actor_for(fam.parent),
        fam.child.id,
        PlanUpdate(
            weekly_total=total,
            subjects=[
                SubjectShareDTO(
                    subject_code="math",
                    percent=100,
                    task_types=[TypeShareDTO(task_type_code="numeric", percent=100)],
                )
            ],
        ),
    )


async def add_math_exercises(
    session: AsyncSession,
    fam: FamilyFixture,
    count: int,
    **overrides: Any,
) -> list[Exercise]:
    """
    Insert approved numeric exercises owned by the family.

    :param session: session to write with.
    :param fam: the family fixture.
    :param count: how many.
    :param overrides: extra exercise fields.
    :return: the exercises.
    """
    values: dict[str, Any] = {
        "status": ExerciseStatus.APPROVED,
        "origin": ExerciseOrigin.BOOK,
        "grade": Grade.G1,
        "level": 3,
    }
    values.update(overrides)
    return [
        await make_exercise(session, fam.family.id, **values) for _ in range(count)
    ]


def week_service(session: AsyncSession, **kwargs: Any) -> WeekService:
    """
    Build a week service with fakes.

    :param session: session to use.
    :param kwargs: collaborators to override.
    :return: the service with a fixed clock and seeded randomness.
    """
    registry = build_default_registry(SubjectDeps(llm=FakeLLM()))
    values: dict[str, Any] = {
        "exercises": ExerciseService(session, FakeStorage(), registry),
        "rng": random.Random(1),  # noqa: S311
        "clock": lambda: NOW,
    }
    values.update(kwargs)
    return WeekService(session, **values)

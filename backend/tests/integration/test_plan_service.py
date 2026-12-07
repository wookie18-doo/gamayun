import uuid

import pytest
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.sql.models.enums import Language
from app.services.dto.plan import (
    LanguageShareDTO,
    PlanUpdate,
    SubjectShareDTO,
    TypeShareDTO,
)
from app.services.errors import NotFoundError, PermissionDenied, ValidationError
from app.services.planning.plan_service import PlanService
from tests.integration.family_factories import actor_for, make_family
from tests.integration.planning_helpers import make_child_family, set_math_plan


def _update(*subjects: SubjectShareDTO, total: int = 20) -> PlanUpdate:
    return PlanUpdate(weekly_total=total, subjects=list(subjects))


async def test_set_and_get_plan_round_trip(dbsession: AsyncSession) -> None:
    """The stored plan reads back with per-cell counts that add up."""
    fam = await make_child_family(dbsession)
    plan = await PlanService(dbsession).set_plan(
        actor_for(fam.parent),
        fam.child.id,
        _update(
            SubjectShareDTO(
                subject_code="math",
                percent=60,
                olympiad_percent=70,
                languages=[
                    LanguageShareDTO(language=Language.RU, percent=60),
                    LanguageShareDTO(language=Language.SL, percent=40),
                ],
            ),
            SubjectShareDTO(
                subject_code="spelling",
                percent=40,
                task_types=[
                    TypeShareDTO(task_type_code="words_from_word", percent=40),
                    TypeShareDTO(task_type_code="anagram", percent=60),
                ],
            ),
        ),
    )
    again = await PlanService(dbsession).get_plan(actor_for(fam.parent), fam.child.id)
    assert again == plan
    assert plan.weekly_total == 20
    assert sum(cell.quota for cell in plan.cells) == 20
    math = next(item for item in plan.subjects if item.subject_code == "math")
    assert math.olympiad_percent == 70
    assert {item.language for item in math.languages} == {Language.RU, Language.SL}


async def test_subject_shares_must_add_up_to_100(dbsession: AsyncSession) -> None:
    """Shares of 60 + 30 are rejected."""
    fam = await make_child_family(dbsession)
    with pytest.raises(ValidationError, match="100"):
        await PlanService(dbsession).set_plan(
            actor_for(fam.parent),
            fam.child.id,
            _update(
                SubjectShareDTO(subject_code="math", percent=60),
                SubjectShareDTO(subject_code="spelling", percent=30),
            ),
        )


async def test_zero_percent_subject_is_excluded(dbsession: AsyncSession) -> None:
    """A 0% subject is allowed and gets no cell."""
    fam = await make_child_family(dbsession)
    plan = await PlanService(dbsession).set_plan(
        actor_for(fam.parent),
        fam.child.id,
        _update(
            SubjectShareDTO(subject_code="math", percent=100),
            SubjectShareDTO(subject_code="drawing", percent=0),
        ),
    )
    assert {cell.subject_code for cell in plan.cells if cell.quota} == {"math"}


async def test_unknown_subject_and_foreign_task_type(dbsession: AsyncSession) -> None:
    """Unknown subjects and task types of another subject are rejected."""
    fam = await make_child_family(dbsession)
    service = PlanService(dbsession)
    with pytest.raises(ValidationError, match="unknown subject"):
        await service.set_plan(
            actor_for(fam.parent),
            fam.child.id,
            _update(SubjectShareDTO(subject_code="nope", percent=100)),
        )
    with pytest.raises(ValidationError, match="not in math"):
        await service.set_plan(
            actor_for(fam.parent),
            fam.child.id,
            _update(
                SubjectShareDTO(
                    subject_code="math",
                    percent=100,
                    task_types=[TypeShareDTO(task_type_code="anagram", percent=100)],
                )
            ),
        )


async def test_language_shares_are_validated(dbsession: AsyncSession) -> None:
    """Languages must add up to 100 and be supported."""
    fam = await make_child_family(dbsession)
    with pytest.raises(ValidationError, match="add up"):
        await PlanService(dbsession).set_plan(
            actor_for(fam.parent),
            fam.child.id,
            _update(
                SubjectShareDTO(
                    subject_code="math",
                    percent=100,
                    languages=[LanguageShareDTO(language=Language.RU, percent=50)],
                )
            ),
        )
    with pytest.raises(ValidationError, match="unsupported"):
        await PlanService(dbsession).set_plan(
            actor_for(fam.parent),
            fam.child.id,
            _update(
                SubjectShareDTO(
                    subject_code="math",
                    percent=100,
                    languages=[LanguageShareDTO(language=Language.EN, percent=100)],
                )
            ),
        )


async def test_unknown_excluded_book_is_rejected(dbsession: AsyncSession) -> None:
    """Excluding a book the family cannot see is a validation error."""
    fam = await make_child_family(dbsession)
    with pytest.raises(ValidationError, match="book"):
        await PlanService(dbsession).set_plan(
            actor_for(fam.parent),
            fam.child.id,
            PlanUpdate(
                weekly_total=5,
                subjects=[SubjectShareDTO(subject_code="math", percent=100)],
                excluded_book_ids=[uuid.uuid4()],
            ),
        )


async def test_roles_and_foreign_family(dbsession: AsyncSession) -> None:
    """Parents may edit the plan, the child may not, other families see 404."""
    fam = await make_child_family(dbsession)
    other = await make_family(dbsession)
    service = PlanService(dbsession)
    await set_math_plan(dbsession, fam)
    assert (await service.get_plan(actor_for(fam.owner), fam.child.id)).subjects
    with pytest.raises(PermissionDenied):
        await service.get_plan(actor_for(fam.child), fam.child.id)
    with pytest.raises(NotFoundError):
        await service.get_plan(actor_for(other.parent), fam.child.id)
    with pytest.raises(NotFoundError):
        await service.get_plan(actor_for(fam.parent), fam.parent.id)


async def test_replace_keeps_one_plan(dbsession: AsyncSession) -> None:
    """Setting a plan twice replaces the first one."""
    fam = await make_child_family(dbsession)
    await set_math_plan(dbsession, fam, total=4)
    plan = await PlanService(dbsession).set_plan(
        actor_for(fam.parent),
        fam.child.id,
        _update(SubjectShareDTO(subject_code="spelling", percent=100), total=6),
    )
    assert [item.subject_code for item in plan.subjects] == ["spelling"]
    assert plan.weekly_total == 6


async def test_task_type_shares_cannot_all_be_zero(dbsession: AsyncSession) -> None:
    """A subject whose listed task types are all 0% would lose its whole quota."""
    fam = await make_child_family(dbsession)
    with pytest.raises(ValidationError, match="add up to 100"):
        await PlanService(dbsession).set_plan(
            actor_for(fam.parent),
            fam.child.id,
            _update(
                SubjectShareDTO(
                    subject_code="math",
                    percent=100,
                    task_types=[TypeShareDTO(task_type_code="numeric", percent=0)],
                )
            ),
        )


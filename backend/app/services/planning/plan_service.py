import uuid
from dataclasses import dataclass

from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.dal.book_query import BookQuery
from app.dal.child_query import ChildQuery
from app.dal.family_query import FamilyQuery
from app.dal.plan_query import PlanQuery
from app.dal.subject_query import SubjectQuery
from app.db.sql.models.catalog import TaskType
from app.db.sql.models.enums import Language
from app.db.sql.models.family import ChildProfile
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.dto.plan import (
    CellPreviewDTO,
    LanguageShareDTO,
    PlanDTO,
    PlanUpdate,
    SubjectShareDTO,
    TypeShareDTO,
)
from app.services.errors import NotFoundError, ValidationError
from app.services.permissions import Perm, Role
from app.services.planning.planner import SubjectPlan, allocate_cells

_FULL = 100
_TOTAL_MAX = 200


@dataclass(frozen=True)
class PlanSpec:
    """A child's plan prepared for the planner."""

    total: int
    subjects: tuple[SubjectPlan, ...]
    excluded_books: frozenset[uuid.UUID]
    use_generated: bool
    profile: ChildProfile


class PlanService:
    """
    Business logic for a child's week plan: shares, grades, languages, books.

    Reading and writing need ``child:manage``. The plan is replaced as a
    whole; a missing row means "excluded".
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.plans = PlanQuery(session)
        self.children = ChildQuery(session)
        self.family = FamilyQuery(session)
        self.catalog = SubjectQuery(session)
        self.books = BookQuery(session)
        self.access = AccessService(session)

    async def get_plan(self, actor: Actor, child_id: uuid.UUID) -> PlanDTO:
        """
        Read a child's plan with the per-cell task counts it gives.

        :param actor: parent of the child's family.
        :param child_id: child user id.
        :raises NotFoundError: if the child is not in the actor's family.
        :return: the plan.
        """
        family_id = await self._family(actor)
        profile = await self._child(family_id, child_id)
        await self.access.require(actor, family_id, Perm.CHILD_MANAGE)
        return await self._dto(child_id, profile)

    async def set_plan(
        self, actor: Actor, child_id: uuid.UUID, update: PlanUpdate
    ) -> PlanDTO:
        """
        Replace a child's plan.

        :param actor: parent of the child's family.
        :param child_id: child user id.
        :param update: the whole new plan.
        :raises NotFoundError: if the child is not in the actor's family.
        :raises ValidationError: if shares do not add up or refer to nothing.
        :return: the stored plan.
        """
        family_id = await self._family(actor)
        profile = await self._child(family_id, child_id)
        await self.access.require(actor, family_id, Perm.CHILD_MANAGE)
        subjects = await self.catalog.list_enabled_subjects()
        types = await self.catalog.list_enabled_task_types()
        by_code = {item.code: item for item in subjects}
        shares: list[dict[str, object]] = []
        languages: list[dict[str, object]] = []
        seen: set[str] = set()
        for item in update.subjects:
            subject = by_code.get(item.subject_code)
            if subject is None or subject.id is None:
                raise ValidationError(f"unknown subject {item.subject_code}")
            if item.subject_code in seen:
                raise ValidationError(f"subject {item.subject_code} listed twice")
            seen.add(item.subject_code)
            shares.append(
                {
                    "subject_id": subject.id,
                    "task_type_id": None,
                    "percent": item.percent,
                    "grade": item.grade,
                    "olympiad_percent": item.olympiad_percent,
                }
            )
            shares.extend(self._type_rows(item, subject.id, types))
            languages.extend(self._language_rows(item, subject.id))
        active = [item.percent for item in update.subjects if item.percent > 0]
        if active and sum(active) != _FULL:
            raise ValidationError("subject shares must add up to 100")
        excluded = list(dict.fromkeys(update.excluded_book_ids))
        for book_id in excluded:
            if await self.books.get_visible(book_id, family_id) is None:
                raise ValidationError("unknown book in excluded_book_ids")
        await self.plans.replace(child_id, shares, languages, excluded)
        values: dict[str, object] = {"weekly_total": update.weekly_total}
        if update.use_generated is not None:
            values["use_generated"] = update.use_generated
        await self.children.update_profile(profile, values)
        return await self._dto(child_id, profile)

    async def load_spec(self, family_id: uuid.UUID, child_id: uuid.UUID) -> PlanSpec:
        """
        Load a child's plan in the shape the planner wants.

        Callers authorize first; this is not a permission check.

        :param family_id: family of the child.
        :param child_id: child user id.
        :raises NotFoundError: if the child is not in the family.
        :raises ValidationError: if the plan has no subject with a share.
        :return: the prepared plan.
        """
        profile = await self._child(family_id, child_id)
        subjects = await self._subject_plans(child_id, profile)
        if not subjects:
            raise ValidationError("the plan of the child has no subjects")
        excluded = await self.plans.excluded_book_ids(child_id)
        return PlanSpec(
            total=profile.weekly_total,
            subjects=tuple(subjects),
            excluded_books=frozenset(excluded),
            use_generated=profile.use_generated,
            profile=profile,
        )

    async def _subject_plans(
        self, child_id: uuid.UUID, profile: ChildProfile
    ) -> list[SubjectPlan]:
        rows = await self.plans.shares(child_id)
        language_rows = await self.plans.languages(child_id)
        types = await self.catalog.list_enabled_task_types()
        enabled: dict[int, list[int]] = {}
        for task_type in types:
            if task_type.id is not None:
                enabled.setdefault(task_type.subject_id, []).append(task_type.id)
        plans: list[SubjectPlan] = []
        for row in rows:
            if row.task_type_id is not None or row.percent <= 0:
                continue
            explicit = [
                (item.task_type_id, float(item.percent))
                for item in rows
                if item.subject_id == row.subject_id
                and item.task_type_id is not None
                and item.percent > 0
                and item.task_type_id in enabled.get(row.subject_id, [])
            ]
            type_weights = explicit or [
                (type_id, 1.0) for type_id in enabled.get(row.subject_id, [])
            ]
            if not type_weights:
                continue
            langs = [
                (item.language, item.percent)
                for item in language_rows
                if item.subject_id == row.subject_id and item.percent > 0
            ] or [(profile.language, _FULL)]
            plans.append(
                SubjectPlan(
                    subject_id=row.subject_id,
                    percent=row.percent,
                    grade=row.grade or profile.grade,
                    olympiad_percent=row.olympiad_percent or 0,
                    languages=tuple(langs),
                    task_types=tuple(type_weights),
                )
            )
        return plans

    async def _dto(self, child_id: uuid.UUID, profile: ChildProfile) -> PlanDTO:
        rows = await self.plans.shares(child_id)
        language_rows = await self.plans.languages(child_id)
        subject_codes = await self.catalog.subject_codes()
        type_codes = await self.catalog.task_type_codes()
        subjects: list[SubjectShareDTO] = []
        for row in rows:
            if row.task_type_id is not None:
                continue
            subjects.append(
                SubjectShareDTO(
                    subject_code=subject_codes[row.subject_id],
                    percent=row.percent,
                    grade=row.grade,
                    olympiad_percent=row.olympiad_percent,
                    task_types=[
                        TypeShareDTO(
                            task_type_code=type_codes[item.task_type_id],
                            percent=item.percent,
                        )
                        for item in rows
                        if item.subject_id == row.subject_id
                        and item.task_type_id is not None
                    ],
                    languages=[
                        LanguageShareDTO(language=item.language, percent=item.percent)
                        for item in language_rows
                        if item.subject_id == row.subject_id
                    ],
                )
            )
        cells: list[CellPreviewDTO] = []
        plans = await self._subject_plans(child_id, profile)
        for cell in allocate_cells(profile.weekly_total, plans):
            cells.append(
                CellPreviewDTO(
                    subject_code=subject_codes[cell.subject_id],
                    task_type_code=type_codes[cell.task_type_id],
                    quota=cell.quota,
                )
            )
        return PlanDTO(
            child_id=child_id,
            weekly_total=profile.weekly_total,
            use_generated=profile.use_generated,
            subjects=subjects,
            excluded_book_ids=await self.plans.excluded_book_ids(child_id),
            cells=cells,
        )

    @staticmethod
    def _type_rows(
        item: SubjectShareDTO, subject_id: int, types: list[TaskType]
    ) -> list[dict[str, object]]:
        if not item.task_types:
            return []
        ids = {
            task_type.code: task_type.id
            for task_type in types
            if task_type.subject_id == subject_id
        }
        rows: list[dict[str, object]] = []
        seen: set[str] = set()
        for share in item.task_types:
            type_id = ids.get(share.task_type_code)
            if type_id is None:
                raise ValidationError(
                    f"task type {share.task_type_code} is not in {item.subject_code}"
                )
            if share.task_type_code in seen:
                raise ValidationError(f"task type {share.task_type_code} listed twice")
            seen.add(share.task_type_code)
            rows.append(
                {
                    "subject_id": subject_id,
                    "task_type_id": type_id,
                    "percent": share.percent,
                    "grade": None,
                    "olympiad_percent": None,
                }
            )
        active = [share.percent for share in item.task_types if share.percent > 0]
        if sum(active) != _FULL:
            raise ValidationError(
                f"task type shares of {item.subject_code} must add up to 100"
            )
        return rows

    @staticmethod
    def _language_rows(
        item: SubjectShareDTO, subject_id: int
    ) -> list[dict[str, object]]:
        if not item.languages:
            return []
        allowed = set(settings.supported_languages)
        rows: list[dict[str, object]] = []
        seen: set[Language] = set()
        for share in item.languages:
            if share.language.value not in allowed:
                raise ValidationError(f"language {share.language.value} unsupported")
            if share.language in seen:
                raise ValidationError(f"language {share.language.value} listed twice")
            seen.add(share.language)
            rows.append(
                {
                    "subject_id": subject_id,
                    "language": share.language,
                    "percent": share.percent,
                }
            )
        active = [share.percent for share in item.languages if share.percent > 0]
        if active and sum(active) != _FULL:
            raise ValidationError(
                f"language shares of {item.subject_code} must add up to 100"
            )
        return rows

    @staticmethod
    async def _family(actor: Actor) -> uuid.UUID:
        if actor.family_id is None:
            raise NotFoundError("family")
        return actor.family_id

    async def _child(self, family_id: uuid.UUID, child_id: uuid.UUID) -> ChildProfile:
        member = await self.family.get_user_with_role(family_id, child_id)
        profile = await self.children.get_profile(child_id)
        if member is None or member[1] != Role.CHILD or profile is None:
            raise NotFoundError("child")
        return profile


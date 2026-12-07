import random
import uuid
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from functools import partial

from loguru import logger
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.dal.exercise_query import ExerciseQuery, PickCriteria
from app.dal.family_query import FamilyQuery
from app.dal.subject_query import SubjectQuery
from app.dal.user_query import UserQuery
from app.dal.week_query import WeekQuery
from app.db.sql.models.enums import (
    AssignmentStatus,
    ExerciseOrigin,
    ExerciseStatus,
    Language,
    WeekStatus,
)
from app.db.sql.models.week import Assignment, Week
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.after_commit import register_after_commit
from app.services.content.exercise_service import ExerciseService
from app.services.dto.exercise import ExerciseUpdate
from app.services.dto.week import (
    AssignmentDTO,
    AssignmentPatch,
    ShortfallDTO,
    WeekDTO,
    WeekSummaryDTO,
    Wish,
)
from app.services.errors import (
    ConflictError,
    NotFoundError,
    PermissionDenied,
    ValidationError,
)
from app.services.permissions import Perm, Role
from app.services.planning.fsm import (
    ensure_assignment_transition,
    ensure_week_transition,
)
from app.services.planning.mapper import WeekMapper
from app.services.planning.plan_service import PlanService, PlanSpec
from app.services.planning.planner import (
    DEFAULT_LEVEL,
    LEVEL_MAX,
    LEVEL_MIN,
    Slot,
    TopicInfo,
    allocate_cells,
    plan_slots,
)
from app.services.planning.ports import (
    ExerciseTranslator,
    SlotGenerator,
    WeekNotifier,
)

_PROMOTED_ORIGINS = (
    ExerciseOrigin.GENERATED,
    ExerciseOrigin.TRANSLATED,
    ExerciseOrigin.EDITED,
)
_STATUS_BY_WEEK = {
    WeekStatus.DRAFT: AssignmentStatus.DRAFT,
    WeekStatus.SCHEDULED: AssignmentStatus.APPROVED,
    WeekStatus.SENT: AssignmentStatus.ISSUED,
}
_WEEK_DAYS = 7
_LEVEL_WINDOW = 1


class WeekService:
    """
    Business logic of a child's week: draft, edits, approval, sending, closing.

    Parents need ``week:edit`` to build and change a draft and
    ``week:approve`` to approve it. Sending and closing belong to the system
    actor (the planning tick). Side effects to people run after commit.
    """

    def __init__(
        self,
        session: AsyncSession,
        *,
        exercises: ExerciseService,
        translator: ExerciseTranslator | None = None,
        generator: SlotGenerator | None = None,
        notifier: WeekNotifier | None = None,
        rng: random.Random | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.session = session
        self.exercise_service = exercises
        self.translator = translator
        self.generator = generator
        self.notifier = notifier
        self.rng = rng or random.Random()  # noqa: S311
        self.clock = clock or (lambda: datetime.now(UTC))
        self.weeks = WeekQuery(session)
        self.exercises = ExerciseQuery(session)
        self.catalog = SubjectQuery(session)
        self.users = UserQuery(session)
        self.family = FamilyQuery(session)
        self.plans = PlanService(session)
        self.access = AccessService(session)
        self.mapper = WeekMapper(session)

    async def get(self, actor: Actor, week_id: uuid.UUID) -> WeekDTO:
        """
        Read a week with its assignments.

        :param actor: parent of the child's family.
        :param week_id: week id.
        :raises NotFoundError: if the week is not in the actor's family.
        :return: the week.
        """
        week = await self._week(actor, week_id, Perm.WEEK_EDIT, lock=False)
        return await self.mapper.week(week, await self.weeks.list_assignments(week.id))

    async def list_weeks(
        self, actor: Actor, child_id: uuid.UUID, from_date: date | None = None
    ) -> list[WeekSummaryDTO]:
        """
        List a child's weeks, newest first.

        :param actor: parent of the child's family.
        :param child_id: child user id.
        :param from_date: keep weeks starting on or after this date.
        :raises NotFoundError: if the child is not in the actor's family.
        :return: week summaries.
        """
        await self._child(actor, child_id, Perm.WEEK_EDIT)
        weeks = await self.weeks.list_for_child(child_id, from_date)
        counts = await self.weeks.week_counts([week.id for week in weeks])
        empty = (0, 0, 0, 0)
        return [
            WeekSummaryDTO(
                id=week.id,
                child_id=week.child_id,
                starts_on=week.starts_on,
                status=week.status,
                send_at=week.send_at,
                total=counts.get(week.id, empty)[0],
                done=counts.get(week.id, empty)[1],
                carried=counts.get(week.id, empty)[2],
                not_done=counts.get(week.id, empty)[3],
            )
            for week in weeks
        ]

    async def build_draft(
        self, actor: Actor, child_id: uuid.UUID, starts_on: date
    ) -> WeekDTO:
        """
        Build the draft of a week; return the week if it already exists.

        Tasks still ``issued`` in earlier sent weeks reserve their cells, so
        the draft does not grow without limit.

        :param actor: parent, or the system actor.
        :param child_id: child user id.
        :param starts_on: first day of the week.
        :raises NotFoundError: if the child is not in the actor's family.
        :raises ValidationError: if the child has no plan.
        :return: the draft with its assignments and unfilled places.
        """
        family_id, _ = await self._child(actor, child_id, Perm.WEEK_EDIT)
        existing = await self.weeks.get_by_child_start(child_id, starts_on)
        if existing is not None:
            return await self._dto(existing)
        spec = await self.plans.load_spec(family_id, child_id)
        week = await self._create_week(family_id, child_id, starts_on)
        if week is None:
            existing = await self.weeks.get_by_child_start(child_id, starts_on)
            if existing is None:
                raise ConflictError("week could not be created")
            return await self._dto(existing)
        shortfalls = await self._populate(week, spec, copy_carried=False)
        self._after_commit("draft_ready", week.id)
        return await self._dto(week, shortfalls)

    async def regenerate_all(self, actor: Actor, week_id: uuid.UUID) -> WeekDTO:
        """
        Rebuild every task that is neither locked nor carried over.

        :param actor: parent of the child's family.
        :param week_id: draft week.
        :raises ConflictError: if the week is not a draft.
        :return: the rebuilt draft.
        """
        week = await self._draft(actor, week_id, Perm.WEEK_EDIT)
        spec = await self.plans.load_spec(week.family_id, week.child_id)
        current = await self.weeks.list_assignments(week.id)
        dropped = [
            item for item in current if not item.locked and item.carried_from_id is None
        ]
        dropped_exercises = {item.exercise_id for item in dropped}
        await self.weeks.delete_assignments([item.id for item in dropped])
        shortfalls = await self._populate(
            week, spec, copy_carried=False, avoid=dropped_exercises
        )
        return await self._dto(week, shortfalls)

    async def regenerate_one(
        self, actor: Actor, assignment_id: uuid.UUID, wish: Wish | None = None
    ) -> AssignmentDTO:
        """
        Replace one task with another that fits the same place and a wish.

        :param actor: parent of the child's family.
        :param assignment_id: assignment to replace.
        :param wish: what the parent wants instead.
        :raises ConflictError: if the week is not a draft or the task is carried.
        :raises ValidationError: if a code is unknown or nothing fits.
        :return: the assignment with its new exercise.
        """
        wish = wish or Wish()
        assignment, week = await self._draft_assignment(actor, assignment_id)
        if assignment.carried_from_id is not None:
            raise ConflictError("a carried-over task cannot be replaced")
        old = await self.exercises.get(assignment.exercise_id)
        if old is None:
            raise NotFoundError("exercise")
        wish_type_id = wish.task_type_id
        if wish.task_type_code is not None:
            wish_type_id = self._by_code(
                await self.catalog.task_type_ids(assignment.subject_id),
                wish.task_type_code,
                "task type",
            )
        wish_topic_id = wish.topic_id
        if wish.topic_code is not None:
            wish_topic_id = self._by_code(
                await self.catalog.topic_ids(assignment.subject_id),
                wish.topic_code,
                "topic",
            )
        task_type_id = wish_type_id or assignment.task_type_id
        if task_type_id != assignment.task_type_id:
            task_type = await self.catalog.get_task_type(task_type_id)
            if task_type is None or task_type.subject_id != assignment.subject_id:
                raise ValidationError("task type is not in the task's subject")
        spec = await self.plans.load_spec(week.family_id, week.child_id)
        slot = Slot(
            subject_id=assignment.subject_id,
            task_type_id=task_type_id,
            language=wish.language or old.language,
            track=wish.track or old.track,
            grade=wish.grade or old.grade,
            topic_id=wish_topic_id if wish_topic_id is not None else old.topic_id,
            level=_clamp_level(old.level + wish.level_delta),
            star=False,
        )
        exclude = set(await self.weeks.assigned_exercise_ids(week.child_id))
        exclude.add(old.id)
        found = await self._find(week.family_id, spec, slot, exclude, wish.note)
        if found is None:
            raise ValidationError("no matching exercise found")
        assignment.exercise_id = found
        assignment.task_type_id = task_type_id
        await self.session.flush()
        return (await self.mapper.assignments([assignment]))[0]

    async def edit(
        self, actor: Actor, assignment_id: uuid.UUID, changes: ExerciseUpdate
    ) -> AssignmentDTO:
        """
        Edit a task on a copy of its exercise; the base keeps the original.

        :param actor: parent of the child's family.
        :param assignment_id: assignment to edit.
        :param changes: fields to change.
        :raises ConflictError: if the week is not a draft.
        :return: the assignment pointing at the edited copy.
        """
        assignment, week = await self._draft_assignment(actor, assignment_id)
        copy = await self.exercise_service.edit_copy(
            actor, assignment.exercise_id, changes, family_id=week.family_id
        )
        assignment.exercise_id = copy.id
        await self.session.flush()
        return (await self.mapper.assignments([assignment]))[0]

    async def remove(self, actor: Actor, assignment_id: uuid.UUID) -> None:
        """
        Remove a task from a draft week.

        :param actor: parent of the child's family.
        :param assignment_id: assignment to remove.
        :raises ConflictError: if the week is not a draft.
        """
        assignment, _ = await self._draft_assignment(actor, assignment_id)
        await self.weeks.delete_assignments([assignment.id])

    async def add(
        self, actor: Actor, week_id: uuid.UUID, exercise_id: uuid.UUID
    ) -> AssignmentDTO:
        """
        Add an exercise of the base to a draft week.

        :param actor: parent of the child's family.
        :param week_id: draft week.
        :param exercise_id: exercise the family may see.
        :raises NotFoundError: if the exercise is not visible.
        :raises ConflictError: if the week is not a draft or has the exercise.
        :return: the new assignment.
        """
        week = await self._draft(actor, week_id, Perm.WEEK_EDIT)
        exercise = await self.exercises.get_visible(exercise_id, week.family_id)
        if exercise is None:
            raise NotFoundError("exercise")
        current = await self.weeks.list_assignments(week.id)
        if any(item.exercise_id == exercise.id for item in current):
            raise ConflictError("the exercise is already in the week")
        assignment = await self.weeks.assignments.create(
            week_id=week.id,
            child_id=week.child_id,
            exercise_id=exercise.id,
            subject_id=exercise.subject_id,
            task_type_id=exercise.task_type_id,
            position=max((item.position for item in current), default=-1) + 1,
            status=AssignmentStatus.DRAFT,
        )
        return (await self.mapper.assignments([assignment]))[0]

    async def lock(
        self, actor: Actor, assignment_id: uuid.UUID, locked: bool = True
    ) -> AssignmentDTO:
        """
        Lock or unlock a task so "regenerate all" keeps or replaces it.

        :param actor: parent of the child's family.
        :param assignment_id: assignment id.
        :param locked: new state.
        :raises ConflictError: if the week is not a draft.
        :return: the assignment.
        """
        assignment, _ = await self._draft_assignment(actor, assignment_id)
        assignment.locked = locked
        await self.session.flush()
        return (await self.mapper.assignments([assignment]))[0]

    async def approve(
        self, actor: Actor, week_id: uuid.UUID, send_at: datetime | None = None
    ) -> WeekDTO:
        """
        Approve a week: send it now, or schedule it for ``send_at``.

        Generated, translated and edited cards used by the week become
        ``approved`` and join the base.

        :param actor: parent of the child's family.
        :param week_id: week to approve.
        :param send_at: sending time with a time zone; past or empty sends now.
        :raises ConflictError: if the week is already sent or closed.
        :raises ValidationError: if the week is empty or ``send_at`` is naive.
        :return: the approved week.
        """
        week = await self._week(actor, week_id, Perm.WEEK_APPROVE)
        if week.status not in (WeekStatus.DRAFT, WeekStatus.SCHEDULED):
            raise ConflictError(f"week is already {week.status.value}")
        if send_at is not None and send_at.tzinfo is None:
            raise ValidationError("send_at must have a time zone")
        assignments = await self.weeks.list_assignments(week.id)
        if not assignments:
            raise ValidationError("the week has no tasks")
        now = self.clock()
        week.approved_by = actor.user_id
        week.approved_at = now
        if send_at is None or send_at <= now:
            await self._send(week, assignments, now)
        else:
            await self._schedule(week, assignments, send_at)
        await self.session.flush()
        return await self._dto(week, assignments=assignments)

    async def reschedule(
        self, actor: Actor, week_id: uuid.UUID, send_at: datetime
    ) -> WeekDTO:
        """
        Change the sending time of a scheduled week.

        :param actor: parent of the child's family.
        :param week_id: scheduled week.
        :param send_at: new time with a time zone, in the future.
        :raises ConflictError: if the week is not scheduled.
        :raises ValidationError: if the time is naive or not in the future.
        :return: the week.
        """
        week = await self._week(actor, week_id, Perm.WEEK_APPROVE)
        if week.status != WeekStatus.SCHEDULED:
            raise ConflictError("only a scheduled week can be rescheduled")
        if send_at.tzinfo is None or send_at <= self.clock():
            raise ValidationError("send_at must be a future time with a time zone")
        week.send_at = send_at
        await self.session.flush()
        return await self._dto(week)

    async def unschedule(self, actor: Actor, week_id: uuid.UUID) -> WeekDTO:
        """
        Take a scheduled week back to a draft for edits.

        :param actor: parent of the child's family.
        :param week_id: scheduled week.
        :raises ConflictError: if the week is not scheduled.
        :return: the draft.
        """
        week = await self._week(actor, week_id, Perm.WEEK_APPROVE)
        ensure_week_transition(week.status, WeekStatus.DRAFT)
        assignments = await self.weeks.list_assignments(week.id)
        for item in assignments:
            ensure_assignment_transition(item.status, AssignmentStatus.DRAFT)
            item.status = AssignmentStatus.DRAFT
        week.status = WeekStatus.DRAFT
        week.send_at = None
        week.approved_by = None
        week.approved_at = None
        await self.session.flush()
        return await self._dto(week, assignments=assignments)

    async def due_week_ids(self, actor: Actor) -> list[uuid.UUID]:
        """
        List scheduled weeks whose sending time has come (locks them).

        :param actor: the system actor.
        :raises PermissionDenied: if the actor is not the system.
        :return: week ids.
        """
        self._require_system(actor)
        return [week.id for week in await self.weeks.due_scheduled(self.clock())]

    async def send(self, actor: Actor, week_id: uuid.UUID) -> bool:
        """
        Send a scheduled week to the child; does nothing if it is not due.

        :param actor: the system actor.
        :param week_id: week id.
        :raises PermissionDenied: if the actor is not the system.
        :return: ``True`` if the week was sent now.
        """
        self._require_system(actor)
        week = await self.weeks.get_for_update(week_id)
        if week is None or week.status != WeekStatus.SCHEDULED:
            return False
        assignments = await self.weeks.list_assignments(week.id)
        await self._send(week, assignments, self.clock())
        await self.session.flush()
        return True

    async def close(self, actor: Actor, week_id: uuid.UUID) -> bool:
        """
        Close a sent week: carry undone tasks into the next week.

        Only tasks still ``issued`` are carried; submitted ones stay in this
        week. A missing next week is created as a draft.

        :param actor: the system actor.
        :param week_id: week id.
        :raises PermissionDenied: if the actor is not the system.
        :return: ``True`` if the week was closed now.
        """
        self._require_system(actor)
        week = await self.weeks.get_for_update(week_id)
        if week is None or week.status != WeekStatus.SENT:
            return False
        issued = [
            item
            for item in await self.weeks.list_assignments(week.id)
            if item.status == AssignmentStatus.ISSUED
        ]
        if issued:
            await self._carry(week, issued)
        for item in issued:
            ensure_assignment_transition(item.status, AssignmentStatus.CARRIED_OVER)
            item.status = AssignmentStatus.CARRIED_OVER
        ensure_week_transition(week.status, WeekStatus.CLOSED)
        week.status = WeekStatus.CLOSED
        week.closed_at = self.clock()
        await self.session.flush()
        self._after_commit("week_closed", week.id)
        return True

    async def update_assignment(
        self, actor: Actor, assignment_id: uuid.UUID, patch: AssignmentPatch
    ) -> AssignmentDTO:
        """
        Lock a task and/or edit it on a copy of its exercise.

        :param actor: parent of the child's family.
        :param assignment_id: assignment to change.
        :param patch: new lock state and/or exercise changes.
        :raises ConflictError: if the week is not a draft.
        :return: the assignment after the changes.
        """
        assignment, _ = await self._draft_assignment(actor, assignment_id)
        result = (await self.mapper.assignments([assignment]))[0]
        if patch.exercise is not None:
            result = await self.edit(actor, assignment_id, patch.exercise)
        if patch.locked is not None:
            result = await self.lock(actor, assignment_id, patch.locked)
        return result

    async def _carry(self, week: Week, issued: Sequence[Assignment]) -> None:
        following = await self.weeks.next_week(week.child_id, week.starts_on)
        if following is None:
            await self._next_draft(week)
            return
        if following.status == WeekStatus.CLOSED:
            return
        copied = await self.weeks.has_copy_of(following.id, [item.id for item in issued])
        await self._copy_assignments(
            following, [item for item in issued if item.id not in copied]
        )

    async def _next_draft(self, week: Week) -> Week:
        starts_on = week.starts_on + timedelta(days=_WEEK_DAYS)
        created = await self._create_week(week.family_id, week.child_id, starts_on)
        if created is None:
            existing = await self.weeks.get_by_child_start(week.child_id, starts_on)
            if existing is None:
                raise ConflictError("next week could not be created")
            return existing
        try:
            spec: PlanSpec | None = await self.plans.load_spec(
                week.family_id, week.child_id
            )
        except ValidationError:
            spec = None
        await self._populate(created, spec, copy_carried=True)
        self._after_commit("draft_ready", created.id)
        return created

    async def _create_week(
        self, family_id: uuid.UUID, child_id: uuid.UUID, starts_on: date
    ) -> Week | None:
        try:
            async with self.session.begin_nested():
                return await self.weeks.create(
                    family_id=family_id,
                    child_id=child_id,
                    starts_on=starts_on,
                    status=WeekStatus.DRAFT,
                )
        except IntegrityError:
            return None

    async def _populate(
        self,
        week: Week,
        spec: PlanSpec | None,
        *,
        copy_carried: bool,
        avoid: set[uuid.UUID] | None = None,
    ) -> list[ShortfallDTO]:
        sources = await self.weeks.carry_candidates(week.child_id, week.starts_on)
        if copy_carried:
            await self._copy_assignments(week, sources)
        if spec is None:
            return []
        current = await self.weeks.list_assignments(week.id)
        reserved = [] if copy_carried else sources
        filled: Counter[tuple[int, int]] = Counter(
            (item.subject_id, item.task_type_id) for item in [*current, *reserved]
        )
        cells = allocate_cells(spec.total, spec.subjects)
        topics: dict[int, list[TopicInfo]] = {}
        today = self.clock().date()
        for subject in spec.subjects:
            stats = await self.weeks.topic_stats(
                week.child_id, subject.subject_id, today, DEFAULT_LEVEL
            )
            topics[subject.subject_id] = [
                TopicInfo(
                    topic_id=topic_id,
                    level=level,
                    recent_errors=errors,
                    weeks_since_seen=weeks_since,
                )
                for topic_id, level, errors, weeks_since in stats
            ]
        slots = plan_slots(spec.subjects, cells, filled, topics, self.rng)
        exclude = set(await self.weeks.assigned_exercise_ids(week.child_id))
        exclude |= avoid or set()
        return await self._fill(week, spec, slots, exclude)

    async def _copy_assignments(
        self, week: Week, sources: Sequence[Assignment]
    ) -> None:
        status = _STATUS_BY_WEEK[week.status]
        current = await self.weeks.list_assignments(week.id)
        position = max((item.position for item in current), default=-1) + 1
        taken = {item.exercise_id for item in current}
        for source in sources:
            if source.exercise_id in taken:
                continue
            await self.weeks.assignments.create(
                week_id=week.id,
                child_id=week.child_id,
                exercise_id=source.exercise_id,
                subject_id=source.subject_id,
                task_type_id=source.task_type_id,
                position=position,
                status=status,
                carried_from_id=source.id,
            )
            position += 1

    async def _fill(
        self,
        week: Week,
        spec: PlanSpec,
        slots: Sequence[Slot],
        exclude: set[uuid.UUID],
        note: str | None = None,
    ) -> list[ShortfallDTO]:
        current = await self.weeks.list_assignments(week.id)
        position = max((item.position for item in current), default=-1) + 1
        missing: Counter[tuple[int, int]] = Counter()
        for slot in slots:
            found = await self._find(week.family_id, spec, slot, exclude, note)
            if found is None:
                missing[(slot.subject_id, slot.task_type_id)] += 1
                continue
            exclude.add(found)
            await self.weeks.assignments.create(
                week_id=week.id,
                child_id=week.child_id,
                exercise_id=found,
                subject_id=slot.subject_id,
                task_type_id=slot.task_type_id,
                position=position,
                status=_STATUS_BY_WEEK[week.status],
            )
            position += 1
        subjects = await self.catalog.subject_codes()
        types = await self.catalog.task_type_codes()
        return [
            ShortfallDTO(
                subject_code=subjects[subject_id],
                task_type_code=types[type_id],
                missing=count,
            )
            for (subject_id, type_id), count in missing.items()
        ]

    async def _find(
        self,
        family_id: uuid.UUID,
        spec: PlanSpec,
        slot: Slot,
        exclude: set[uuid.UUID],
        note: str | None,
    ) -> uuid.UUID | None:
        found = await self._pick(family_id, spec, slot, slot.language, exclude)
        if found is None:
            found = await self._translated(family_id, spec, slot, exclude)
        if found is None and spec.use_generated and self.generator is not None:
            found = await self.generator.generate_for_slot(family_id, slot, note)
        return found

    async def _pick(
        self,
        family_id: uuid.UUID,
        spec: PlanSpec,
        slot: Slot,
        language: Language,
        exclude: set[uuid.UUID],
    ) -> uuid.UUID | None:
        low = _clamp_level(slot.level - _LEVEL_WINDOW)
        high = _clamp_level(slot.level + _LEVEL_WINDOW)
        windows = [
            (slot.topic_id, low, high),
            (None, low, high),
            (None, LEVEL_MIN, LEVEL_MAX),
        ]
        tried: set[tuple[object, int | None, int, int]] = set()
        for track in (slot.track, None):
            for topic_id, level_min, level_max in windows:
                key = (track, topic_id, level_min, level_max)
                if key in tried:
                    continue
                tried.add(key)
                criteria = PickCriteria(
                    subject_id=slot.subject_id,
                    task_type_id=slot.task_type_id,
                    grade=slot.grade,
                    language=language,
                    track=track,
                    topic_id=topic_id,
                    level_min=level_min,
                    level_max=level_max,
                    exclude_ids=frozenset(exclude),
                    excluded_book_ids=spec.excluded_books,
                    use_generated=spec.use_generated,
                )
                rows = await self.exercises.pick_candidates(family_id, criteria, 1)
                if rows:
                    return rows[0].id
        return None

    async def _translated(
        self,
        family_id: uuid.UUID,
        spec: PlanSpec,
        slot: Slot,
        exclude: set[uuid.UUID],
    ) -> uuid.UUID | None:
        if self.translator is None:
            return None
        task_type = await self.catalog.get_task_type(slot.task_type_id)
        if task_type is None or not task_type.translatable:
            return None
        for code in settings.supported_languages:
            try:
                source_language = Language(code)
            except ValueError:
                continue
            if source_language == slot.language:
                continue
            source = await self._pick(family_id, spec, slot, source_language, exclude)
            if source is None:
                continue
            try:
                translated = await self.translator.translate_exercise(
                    Actor.system(),
                    source,
                    slot.language.value,
                    family_id=family_id,
                )
            except (ValidationError, NotFoundError, ConflictError):
                logger.warning("translation of {} failed", source)
                continue
            if translated.id not in exclude:
                return translated.id
        return None

    async def _send(
        self, week: Week, assignments: Sequence[Assignment], now: datetime
    ) -> None:
        ensure_week_transition(week.status, WeekStatus.SENT)
        for item in assignments:
            if item.status != AssignmentStatus.ISSUED:
                ensure_assignment_transition(item.status, AssignmentStatus.ISSUED)
                item.status = AssignmentStatus.ISSUED
        week.status = WeekStatus.SENT
        week.sent_at = now
        await self._promote(week, assignments)
        self._after_commit("week_sent", week.id)

    async def _schedule(
        self, week: Week, assignments: Sequence[Assignment], send_at: datetime
    ) -> None:
        if week.status == WeekStatus.DRAFT:
            ensure_week_transition(week.status, WeekStatus.SCHEDULED)
            week.status = WeekStatus.SCHEDULED
        for item in assignments:
            if item.status == AssignmentStatus.DRAFT:
                ensure_assignment_transition(item.status, AssignmentStatus.APPROVED)
                item.status = AssignmentStatus.APPROVED
        week.send_at = send_at
        await self._promote(week, assignments)

    async def _promote(self, week: Week, assignments: Sequence[Assignment]) -> None:
        rows = await self.exercises.list_by_ids([item.exercise_id for item in assignments])
        for row in rows:
            if (
                row.status == ExerciseStatus.CANDIDATE
                and row.origin in _PROMOTED_ORIGINS
                and row.family_id == week.family_id
            ):
                row.status = ExerciseStatus.APPROVED

    def _after_commit(self, event: str, week_id: uuid.UUID) -> None:
        if self.notifier is None:
            return
        register_after_commit(
            self.session, partial(getattr(self.notifier, event), week_id)
        )

    @staticmethod
    def _require_system(actor: Actor) -> None:
        if not actor.is_system:
            raise PermissionDenied("only the system may do this")

    async def _dto(
        self,
        week: Week,
        shortfalls: Sequence[ShortfallDTO] = (),
        assignments: Sequence[Assignment] | None = None,
    ) -> WeekDTO:
        rows = (
            assignments
            if assignments is not None
            else await self.weeks.list_assignments(week.id)
        )
        return await self.mapper.week(week, rows, shortfalls)

    async def _child(
        self, actor: Actor, child_id: uuid.UUID, perm: Perm
    ) -> tuple[uuid.UUID, uuid.UUID]:
        user = await self.users.get_by_id(child_id)
        if user is None:
            raise NotFoundError("child")
        await self.access.require(actor, user.family_id, perm)
        member = await self.family.get_user_with_role(user.family_id, child_id)
        if member is None or member[1] != Role.CHILD:
            raise NotFoundError("child")
        return user.family_id, child_id

    async def _week(
        self, actor: Actor, week_id: uuid.UUID, perm: Perm, *, lock: bool = True
    ) -> Week:
        week = (
            await self.weeks.get_for_update(week_id)
            if lock
            else await self.weeks.get(week_id)
        )
        if week is None:
            raise NotFoundError("week")
        await self.access.require(actor, week.family_id, perm)
        return week

    async def _draft(self, actor: Actor, week_id: uuid.UUID, perm: Perm) -> Week:
        week = await self._week(actor, week_id, perm)
        if week.status != WeekStatus.DRAFT:
            raise ConflictError("only a draft week can be changed")
        return week

    async def _draft_assignment(
        self, actor: Actor, assignment_id: uuid.UUID
    ) -> tuple[Assignment, Week]:
        assignment = await self.weeks.get_assignment(assignment_id)
        if assignment is None:
            raise NotFoundError("assignment")
        week = await self._draft(actor, assignment.week_id, Perm.WEEK_EDIT)
        return assignment, week

    @staticmethod
    def _by_code(ids: dict[str, int], code: str, label: str) -> int:
        if code not in ids:
            raise ValidationError(f"unknown {label} {code} for this subject")
        return ids[code]


def _clamp_level(level: int) -> int:
    return min(LEVEL_MAX, max(LEVEL_MIN, level))

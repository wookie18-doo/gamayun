import uuid
from collections.abc import Collection
from datetime import date, datetime, timedelta

from sqlalchemy import delete, func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.sql.base_query import BaseQuery
from app.db.sql.models.catalog import Topic
from app.db.sql.models.enums import AssignmentStatus, WeekStatus
from app.db.sql.models.exercise import Exercise
from app.db.sql.models.progress import SkillLevel
from app.db.sql.models.week import Assignment, Week

ERROR_WINDOW_DAYS = 28


class AssignmentQuery(BaseQuery[Assignment]):
    """Plain CRUD over assignments."""

    _model = Assignment


class WeekQuery(BaseQuery[Week]):
    """Week and assignment lookups used by the planning services."""

    _model = Week

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)
        self.assignments = AssignmentQuery(session)

    async def get_for_update(self, week_id: uuid.UUID) -> Week | None:
        """
        Fetch a week and lock its row.

        :param week_id: week id.
        :return: the week, or ``None``.
        """
        result = await self.session.exec(
            select(Week)
            .where(Week.id == week_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return result.first()

    async def get_by_child_start(
        self, child_id: uuid.UUID, starts_on: date
    ) -> Week | None:
        """
        Fetch the week of a child that starts on a date.

        :param child_id: child user id.
        :param starts_on: first day of the week.
        :return: the week, or ``None``.
        """
        result = await self.session.exec(
            select(Week).where(Week.child_id == child_id, Week.starts_on == starts_on)
        )
        return result.first()

    async def list_for_child(
        self, child_id: uuid.UUID, from_date: date | None, limit: int = 52
    ) -> list[Week]:
        """
        List a child's weeks, newest first.

        :param child_id: child user id.
        :param from_date: keep weeks starting on or after this date.
        :param limit: maximum rows.
        :return: weeks.
        """
        query = select(Week).where(Week.child_id == child_id)
        if from_date is not None:
            query = query.where(Week.starts_on >= from_date)
        result = await self.session.exec(
            query.order_by(col(Week.starts_on).desc()).limit(limit)
        )
        return list(result.all())

    async def due_scheduled(self, now: datetime, limit: int = 50) -> list[Week]:
        """
        Lock scheduled weeks whose sending time has come.

        Other workers skip the locked rows, so a week is sent once.

        :param now: current time.
        :param limit: maximum rows.
        :return: due weeks.
        """
        result = await self.session.exec(
            select(Week)
            .where(Week.status == WeekStatus.SCHEDULED, col(Week.send_at) <= now)
            .order_by(col(Week.send_at))
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return list(result.all())

    async def list_assignments(self, week_id: uuid.UUID) -> list[Assignment]:
        """
        List a week's assignments in order.

        :param week_id: week id.
        :return: assignments by position.
        """
        result = await self.session.exec(
            select(Assignment)
            .where(Assignment.week_id == week_id)
            .order_by(col(Assignment.position), col(Assignment.created_at))
        )
        return list(result.all())

    async def get_assignment(
        self, assignment_id: uuid.UUID, for_update: bool = False
    ) -> Assignment | None:
        """
        Fetch an assignment, optionally locking it.

        :param assignment_id: assignment id.
        :param for_update: lock the row.
        :return: the assignment, or ``None``.
        """
        query = select(Assignment).where(Assignment.id == assignment_id)
        if for_update:
            query = query.with_for_update().execution_options(populate_existing=True)
        result = await self.session.exec(query)
        return result.first()

    async def delete_assignments(self, ids: Collection[uuid.UUID]) -> None:
        """
        Delete assignments by id.

        :param ids: assignment ids.
        """
        if ids:
            await self.session.exec(  # type: ignore[call-overload]
                delete(Assignment).where(col(Assignment.id).in_(ids))
            )
            await self.session.flush()

    async def carry_candidates(
        self, child_id: uuid.UUID, before: date
    ) -> list[Assignment]:
        """
        List issued tasks of earlier sent weeks that are not carried yet.

        :param child_id: child user id.
        :param before: only weeks starting before this date.
        :return: assignments still ``issued``.
        """
        copied = select(col(Assignment.carried_from_id)).where(
            col(Assignment.carried_from_id).is_not(None)
        )
        result = await self.session.exec(
            select(Assignment)
            .join(Week, col(Week.id) == col(Assignment.week_id))
            .where(
                Assignment.child_id == child_id,
                Assignment.status == AssignmentStatus.ISSUED,
                Week.status == WeekStatus.SENT,
                Week.starts_on < before,
                col(Assignment.id).not_in(copied),
            )
            .order_by(col(Week.starts_on), col(Assignment.position))
        )
        return list(result.all())

    async def next_week(self, child_id: uuid.UUID, after: date) -> Week | None:
        """
        Fetch the child's earliest week that starts after a date.

        :param child_id: child user id.
        :param after: date to compare with.
        :return: the week, or ``None``.
        """
        result = await self.session.exec(
            select(Week)
            .where(Week.child_id == child_id, Week.starts_on > after)
            .order_by(col(Week.starts_on))
            .limit(1)
        )
        return result.first()

    async def has_copy_of(
        self, week_id: uuid.UUID, source_ids: Collection[uuid.UUID]
    ) -> set[uuid.UUID]:
        """
        Tell which assignments already have a carried copy in a week.

        :param week_id: week that may hold the copies.
        :param source_ids: candidate source assignment ids.
        :return: ids that are already copied there.
        """
        if not source_ids:
            return set()
        result = await self.session.exec(
            select(Assignment.carried_from_id).where(
                Assignment.week_id == week_id,
                col(Assignment.carried_from_id).in_(source_ids),
            )
        )
        return {item for item in result.all() if item is not None}

    async def assigned_exercise_ids(self, child_id: uuid.UUID) -> set[uuid.UUID]:
        """
        Collect exercises a child already had, with their translation family.

        Carried-over tasks do not count: they were never solved. A task and
        its translations count as one.

        :param child_id: child user id.
        :return: exercise ids that must not be picked again.
        """
        result = await self.session.exec(
            select(Assignment.exercise_id).where(
                Assignment.child_id == child_id,
                Assignment.status != AssignmentStatus.CARRIED_OVER,
            )
        )
        base = set(result.all())
        if not base:
            return set()
        related = await self.session.exec(
            select(Exercise.id, Exercise.translation_of_id).where(
                col(Exercise.id).in_(base) | col(Exercise.translation_of_id).in_(base)
            )
        )
        closure = set(base)
        for exercise_id, source_id in related.all():
            closure.add(exercise_id)
            if source_id is not None:
                closure.add(source_id)
        return closure

    async def week_counts(
        self, week_ids: Collection[uuid.UUID]
    ) -> dict[uuid.UUID, tuple[int, int, int, int]]:
        """
        Count assignments and their outcomes per week.

        :param week_ids: week ids.
        :return: ``{week_id: (total, done, carried_over, not_done)}``.
        """
        if not week_ids:
            return {}
        done = func.count().filter(col(Assignment.status) == AssignmentStatus.DONE)
        carried = func.count().filter(
            col(Assignment.status) == AssignmentStatus.CARRIED_OVER
        )
        not_done = func.count().filter(
            col(Assignment.status) == AssignmentStatus.NOT_DONE
        )
        result = await self.session.exec(
            select(Assignment.week_id, func.count(), done, carried, not_done)
            .where(col(Assignment.week_id).in_(week_ids))
            .group_by(col(Assignment.week_id))
        )
        return {
            week_id: (total, finished, moved, missed)
            for week_id, total, finished, moved, missed in result.all()
        }

    async def topic_stats(
        self,
        child_id: uuid.UUID,
        subject_id: int,
        today: date,
        default_level: int,
    ) -> list[tuple[int, int, int, int | None]]:
        """
        Collect level, recent errors and staleness of a subject's topics.

        :param child_id: child user id.
        :param subject_id: subject id.
        :param today: reference date.
        :param default_level: level of a topic without a skill row.
        :return: ``(topic_id, level, recent_errors, weeks_since_seen)`` per topic.
        """
        topics = (
            await self.session.exec(select(Topic.id).where(Topic.subject_id == subject_id))
        ).all()
        levels = dict(
            (
                await self.session.exec(
                    select(SkillLevel.topic_id, SkillLevel.level).where(
                        SkillLevel.child_id == child_id
                    )
                )
            ).all()
        )
        since = today - timedelta(days=ERROR_WINDOW_DAYS)
        errors = dict(
            (
                await self.session.exec(
                    select(Exercise.topic_id, func.count())
                    .join(Assignment, col(Assignment.exercise_id) == col(Exercise.id))
                    .join(Week, col(Week.id) == col(Assignment.week_id))
                    .where(
                        Assignment.child_id == child_id,
                        Assignment.status == AssignmentStatus.NOT_DONE,
                        Week.starts_on >= since,
                        col(Exercise.topic_id).is_not(None),
                    )
                    .group_by(col(Exercise.topic_id))
                )
            ).all()
        )
        seen = dict(
            (
                await self.session.exec(
                    select(Exercise.topic_id, func.max(Week.starts_on))
                    .join(Assignment, col(Assignment.exercise_id) == col(Exercise.id))
                    .join(Week, col(Week.id) == col(Assignment.week_id))
                    .where(
                        Assignment.child_id == child_id,
                        col(Exercise.topic_id).is_not(None),
                    )
                    .group_by(col(Exercise.topic_id))
                )
            ).all()
        )
        stats: list[tuple[int, int, int, int | None]] = []
        for topic_id in topics:
            if topic_id is None:
                continue
            last = seen.get(topic_id)
            stats.append(
                (
                    topic_id,
                    levels.get(topic_id, default_level),
                    errors.get(topic_id, 0),
                    (today - last).days // 7 if last else None,
                )
            )
        return stats

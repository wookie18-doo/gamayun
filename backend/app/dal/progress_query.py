import uuid
from datetime import date

from sqlalchemy import func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.sql.base_query import BaseQuery
from app.db.sql.models.catalog import Subject, Topic
from app.db.sql.models.enums import AssignmentStatus, WeekStatus
from app.db.sql.models.exercise import Exercise
from app.db.sql.models.progress import SkillLevel
from app.db.sql.models.week import Assignment, Week


class ProgressQuery(BaseQuery[SkillLevel]):
    """Skill levels of children per topic."""

    _model = SkillLevel

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def get_for_update(
        self, child_id: uuid.UUID, topic_id: int
    ) -> SkillLevel | None:
        """
        Fetch the skill row of a child and topic and lock it.

        :param child_id: child user id.
        :param topic_id: topic id.
        :return: the row, or ``None`` if the child has none yet.
        """
        result = await self.session.exec(
            select(SkillLevel)
            .where(SkillLevel.child_id == child_id, SkillLevel.topic_id == topic_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return result.first()

    async def levels(self, child_id: uuid.UUID) -> list[tuple[SkillLevel, Topic, str]]:
        """
        List a child's skill levels with their topics and subject codes.

        :param child_id: child user id.
        :return: ``(level row, topic, subject code)`` ordered by subject and topic.
        """
        result = await self.session.exec(
            select(SkillLevel, Topic, Subject.code)
            .join(Topic, col(Topic.id) == col(SkillLevel.topic_id))
            .join(Subject, col(Subject.id) == col(Topic.subject_id))
            .where(SkillLevel.child_id == child_id)
            .order_by(col(Subject.code), col(Topic.code))
        )
        return [(level, topic, code) for level, topic, code in result.all()]

    async def error_counts(
        self, child_id: uuid.UUID, since: date
    ) -> list[tuple[int, int]]:
        """
        Count a child's tasks not done per topic since a date.

        :param child_id: child user id.
        :param since: only weeks starting on or after this date.
        :return: ``(topic_id, errors)`` with the most errors first.
        """
        result = await self.session.exec(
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
            .order_by(func.count().desc(), col(Exercise.topic_id))
        )
        return [(topic_id, count) for topic_id, count in result.all() if topic_id]

    async def week_counts(
        self, child_id: uuid.UUID
    ) -> tuple[uuid.UUID, date, dict[AssignmentStatus, int], int] | None:
        """
        Count the tasks of a child's latest sent week by status.

        :param child_id: child user id.
        :return: ``(week id, starts_on, count per status, carried tasks)``, or
            ``None`` if no week has been sent.
        """
        week = (
            await self.session.exec(
                select(Week)
                .where(Week.child_id == child_id, Week.status == WeekStatus.SENT)
                .order_by(col(Week.starts_on).desc())
                .limit(1)
            )
        ).first()
        if week is None:
            return None
        rows = await self.session.exec(
            select(Assignment.status, func.count())
            .where(Assignment.week_id == week.id)
            .group_by(col(Assignment.status))
        )
        carried = (
            await self.session.exec(
                select(func.count())
                .select_from(Assignment)
                .where(
                    Assignment.week_id == week.id,
                    col(Assignment.carried_from_id).is_not(None),
                )
            )
        ).one()
        return week.id, week.starts_on, {status: count for status, count in rows.all()}, int(carried)

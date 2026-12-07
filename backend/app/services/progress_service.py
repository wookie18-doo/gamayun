import uuid
from datetime import date, timedelta

from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.family_query import FamilyQuery
from app.dal.progress_query import ProgressQuery
from app.dal.subject_query import SubjectQuery
from app.db.sql.models.enums import AssignmentStatus, VerdictResult
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.dto.progress import (
    ErrorTopicDTO,
    ProgressDTO,
    TopicLevelDTO,
    WeekProgressDTO,
)
from app.services.errors import NotFoundError
from app.services.permissions import Perm, Role

LEVEL_MIN = 1
LEVEL_MAX = 10
START_LEVEL = 3
_STEP = {VerdictResult.DONE: 1, VerdictResult.NOT_DONE: -1}
ERROR_WINDOW_DAYS = 28
ERROR_TOPICS_LIMIT = 5


class ProgressService:
    """
    Keeps the skill level of a child per topic.

    A task done raises the level of its topic, a task not done lowers it. A
    parent who corrects a result moves the level by the difference. Only
    final verdicts of a parent reach this service.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.queries = ProgressQuery(session)
        self.family = FamilyQuery(session)
        self.catalog = SubjectQuery(session)
        self.access = AccessService(session)

    async def apply(
        self,
        child_id: uuid.UUID,
        topic_id: int | None,
        previous: VerdictResult | None,
        new: VerdictResult,
    ) -> None:
        """
        Record a parent's final result for a task of a topic.

        :param child_id: child user id.
        :param topic_id: topic of the task; nothing happens without one.
        :param previous: the earlier final result, if the parent corrects it.
        :param new: the new final result, ``done`` or ``not_done``.
        """
        if topic_id is None or new not in _STEP:
            return
        row = await self.queries.get_for_update(child_id, topic_id)
        if row is None:
            row = await self.queries.create(
                child_id=child_id, topic_id=topic_id, level=START_LEVEL
            )
        shift = _STEP[new] - (_STEP[previous] if previous in _STEP else 0)
        row.level = min(LEVEL_MAX, max(LEVEL_MIN, row.level + shift))
        if previous is None:
            row.attempts += 1
        if new == VerdictResult.DONE and previous != VerdictResult.DONE:
            row.correct += 1
        if previous == VerdictResult.DONE and new != VerdictResult.DONE:
            row.correct -= 1
        await self.queries.session.flush()

    async def get_progress(
        self, actor: Actor, child_id: uuid.UUID, today: date | None = None
    ) -> ProgressDTO:
        """
        Show a child's levels per topic, typical errors and the current week.

        Parents see any child of the family; a child sees only their own.

        :param actor: parent of the family, or the child themself.
        :param child_id: child user id.
        :param today: reference date for the error window; today by default.
        :raises NotFoundError: if the child is not visible to the actor.
        :return: the progress.
        """
        if actor.family_id is None or actor.user_id is None:
            raise NotFoundError("child")
        await self.access.require(actor, actor.family_id, Perm.PROGRESS_VIEW)
        viewer = await self.family.get_user_with_role(actor.family_id, actor.user_id)
        member = await self.family.get_user_with_role(actor.family_id, child_id)
        if member is None or member[1] != Role.CHILD:
            raise NotFoundError("child")
        if viewer is not None and viewer[1] == Role.CHILD and actor.user_id != child_id:
            raise NotFoundError("child")
        levels = [
            TopicLevelDTO(
                subject_code=code,
                topic_code=topic.code,
                topic_name=topic.name,
                level=row.level,
                attempts=row.attempts,
                correct=row.correct,
            )
            for row, topic, code in await self.queries.levels(child_id)
        ]
        since = (today or date.today()) - timedelta(days=ERROR_WINDOW_DAYS)
        return ProgressDTO(
            child_id=child_id,
            levels=levels,
            error_topics=await self._error_topics(child_id, since),
            week=await self._week(child_id),
        )

    async def _error_topics(
        self, child_id: uuid.UUID, since: date
    ) -> list[ErrorTopicDTO]:
        topics = {item.id: item for item in await self.catalog.list_topics()}
        subjects = await self.catalog.subject_codes()
        result: list[ErrorTopicDTO] = []
        for topic_id, errors in await self.queries.error_counts(child_id, since):
            topic = topics.get(topic_id)
            if topic is not None:
                result.append(
                    ErrorTopicDTO(
                        subject_code=subjects[topic.subject_id],
                        topic_code=topic.code,
                        topic_name=topic.name,
                        errors=errors,
                    )
                )
        return result[:ERROR_TOPICS_LIMIT]

    async def _week(self, child_id: uuid.UUID) -> WeekProgressDTO | None:
        counts = await self.queries.week_counts(child_id)
        if counts is None:
            return None
        week_id, starts_on, by_status, carried = counts
        done = by_status.get(AssignmentStatus.DONE, 0)
        not_done = by_status.get(AssignmentStatus.NOT_DONE, 0)
        checking = by_status.get(AssignmentStatus.SUBMITTED, 0) + by_status.get(
            AssignmentStatus.AWAITING_PARENT, 0
        )
        total = sum(
            count
            for status, count in by_status.items()
            if status != AssignmentStatus.CARRIED_OVER
        )
        return WeekProgressDTO(
            week_id=week_id,
            starts_on=starts_on,
            total=total,
            done=done,
            not_done=not_done,
            checking=checking,
            to_do=by_status.get(AssignmentStatus.ISSUED, 0),
            carried=carried,
        )


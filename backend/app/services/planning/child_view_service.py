import uuid

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.checking_query import CheckingQuery
from app.dal.exercise_query import ExerciseQuery
from app.dal.subject_query import SubjectQuery
from app.dal.week_query import WeekQuery
from app.db.sql.models.enums import AssignmentStatus, WeekStatus
from app.db.sql.models.exercise import Exercise
from app.db.sql.models.week import Assignment, Week
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.dto.child_view import (
    CHECKING,
    DONE,
    NOT_DONE,
    TODO,
    ChildResultDTO,
    ChildWeekDTO,
    HintDTO,
    SubjectProgressDTO,
    TaskItemDTO,
    TaskViewDTO,
)
from app.services.errors import NotFoundError
from app.services.permissions import Perm
from app.services.subjects.registry import SubjectRegistry

TITLE_LIMIT = 40
_HANDED_IN = (
    AssignmentStatus.SUBMITTED,
    AssignmentStatus.AWAITING_PARENT,
    AssignmentStatus.DONE,
    AssignmentStatus.NOT_DONE,
)
COUNTED_STATUSES = (AssignmentStatus.ISSUED, *_HANDED_IN)


class ChildViewService:
    """
    What a child sees in the bot: the week, a subject's tasks, a task card.

    Everything is the child's own. A task shows only "checking" until the
    parent decides; the result and the parent's comment come with it.
    """

    def __init__(self, session: AsyncSession, registry: SubjectRegistry) -> None:
        self.session = session
        self.registry = registry
        self.weeks = WeekQuery(session)
        self.exercises = ExerciseQuery(session)
        self.checking = CheckingQuery(session)
        self.catalog = SubjectQuery(session)
        self.access = AccessService(session)

    async def current_week(self, actor: Actor) -> ChildWeekDTO | None:
        """
        Summarise the latest sent week of the child.

        :param actor: the child.
        :return: the week with a counter per subject, or ``None`` if none is sent.
        """
        child_id = await self._child(actor)
        week = await self._latest_week(child_id)
        if week is None:
            return None
        rows = await self._counted(week.id)
        names = {item.id: item.name for item in await self.catalog.list_enabled_subjects()}
        codes = await self.catalog.subject_codes()
        subjects: dict[int, SubjectProgressDTO] = {}
        for item in rows:
            entry = subjects.setdefault(
                item.subject_id,
                SubjectProgressDTO(
                    subject_code=codes[item.subject_id],
                    subject_name=names.get(item.subject_id, codes[item.subject_id]),
                    total=0,
                    handed_in=0,
                ),
            )
            entry.total += 1
            entry.handed_in += item.status in _HANDED_IN
        return ChildWeekDTO(
            week_id=week.id,
            starts_on=week.starts_on,
            total=len(rows),
            handed_in=sum(item.status in _HANDED_IN for item in rows),
            subjects=list(subjects.values()),
        )

    async def subject_tasks(
        self, actor: Actor, week_id: uuid.UUID, subject_code: str
    ) -> list[TaskItemDTO]:
        """
        List the tasks of one subject in a week.

        :param actor: the child.
        :param week_id: week id.
        :param subject_code: subject code.
        :raises NotFoundError: if the week is not the child's.
        :return: tasks in order with their state.
        """
        child_id = await self._child(actor)
        week = await self.weeks.get(week_id)
        if week is None or week.child_id != child_id or week.status != WeekStatus.SENT:
            raise NotFoundError("week")
        subject = await self.catalog.get_subject_by_code(subject_code)
        if subject is None:
            raise NotFoundError("subject")
        rows = [
            item
            for item in await self._counted(week.id)
            if item.subject_id == subject.id
        ]
        cards = {
            row.id: row
            for row in await self.exercises.list_by_ids([i.exercise_id for i in rows])
        }
        types = await self.catalog.task_type_codes()
        return [
            TaskItemDTO(
                assignment_id=item.id,
                number=number,
                title=self._title(
                    cards.get(item.exercise_id), subject_code, types[item.task_type_id]
                ),
                state=_state(item.status),
                carried=item.carried_from_id is not None,
            )
            for number, item in enumerate(rows, start=1)
        ]

    async def task(self, actor: Actor, assignment_id: uuid.UUID) -> TaskViewDTO:
        """
        Show the card of one task.

        :param actor: the child.
        :param assignment_id: assignment id.
        :raises NotFoundError: if the task is not the child's own.
        :return: text, pictures, hint count, state and the result if decided.
        """
        assignment, exercise = await self._own(actor, assignment_id)
        subjects = await self.catalog.subject_codes()
        types = await self.catalog.task_type_codes()
        task_type = await self.catalog.get_task_type(assignment.task_type_id)
        if task_type is None:
            raise NotFoundError("task")
        subject_code = subjects[assignment.subject_id]
        media = await self.exercises.media.list_by_exercises(
            [exercise.id], answer=False
        )
        text = self._card_text(exercise, subject_code, types[assignment.task_type_id])
        result: ChildResultDTO | None = None
        if assignment.status in (AssignmentStatus.DONE, AssignmentStatus.NOT_DONE):
            final = await self.checking.final_verdict(assignment.id)
            result = ChildResultDTO(
                done=assignment.status == AssignmentStatus.DONE,
                comment=final.comment if final is not None else None,
                grade=final.grade if final is not None else None,
            )
        return TaskViewDTO(
            assignment_id=assignment.id,
            week_id=assignment.week_id,
            subject_code=subject_code,
            task_type_code=types[assignment.task_type_id],
            kind=task_type.submission_kind,
            text=text,
            image_keys=[item.storage_key for item in media],
            hint_count=len(exercise.hints),
            state=_state(assignment.status),
            carried=assignment.carried_from_id is not None,
            result=result,
        )

    async def hint(
        self, actor: Actor, assignment_id: uuid.UUID, index: int
    ) -> HintDTO:
        """
        Give one hint of a task on request.

        :param actor: the child.
        :param assignment_id: assignment id.
        :param index: zero-based hint number.
        :raises NotFoundError: if the task or the hint does not exist.
        :return: the hint and whether more follow.
        """
        _, exercise = await self._own(actor, assignment_id)
        if not 0 <= index < len(exercise.hints):
            raise NotFoundError("hint")
        return HintDTO(
            index=index,
            text=exercise.hints[index],
            has_more=index + 1 < len(exercise.hints),
        )

    async def open_tasks(self, actor: Actor) -> list[TaskItemDTO]:
        """
        List the tasks the child can still hand in, across subjects.

        :param actor: the child.
        :return: issued tasks of the latest sent week.
        """
        child_id = await self._child(actor)
        week = await self._latest_week(child_id)
        if week is None:
            return []
        rows = [
            item
            for item in await self._counted(week.id)
            if item.status == AssignmentStatus.ISSUED
        ]
        cards = {
            row.id: row
            for row in await self.exercises.list_by_ids([i.exercise_id for i in rows])
        }
        subjects = await self.catalog.subject_codes()
        types = await self.catalog.task_type_codes()
        return [
            TaskItemDTO(
                assignment_id=item.id,
                number=number,
                title=self._title(
                    cards.get(item.exercise_id),
                    subjects[item.subject_id],
                    types[item.task_type_id],
                ),
                state=TODO,
                carried=item.carried_from_id is not None,
            )
            for number, item in enumerate(rows, start=1)
        ]

    async def _child(self, actor: Actor) -> uuid.UUID:
        if actor.user_id is None or actor.family_id is None:
            raise NotFoundError("child")
        await self.access.require(actor, actor.family_id, Perm.ASSIGNMENT_VIEW_OWN)
        return actor.user_id

    async def _own(
        self, actor: Actor, assignment_id: uuid.UUID
    ) -> tuple[Assignment, Exercise]:
        child_id = await self._child(actor)
        assignment = await self.weeks.get_assignment(assignment_id)
        if assignment is None or assignment.child_id != child_id:
            raise NotFoundError("task")
        if assignment.status not in COUNTED_STATUSES:
            raise NotFoundError("task")
        exercise = await self.exercises.get(assignment.exercise_id)
        if exercise is None:
            raise NotFoundError("task")
        return assignment, exercise

    async def _latest_week(self, child_id: uuid.UUID) -> Week | None:
        result = await self.session.exec(
            select(Week)
            .where(Week.child_id == child_id, Week.status == WeekStatus.SENT)
            .order_by(col(Week.starts_on).desc())
            .limit(1)
        )
        return result.first()

    async def _counted(self, week_id: uuid.UUID) -> list[Assignment]:
        return [
            item
            for item in await self.weeks.list_assignments(week_id)
            if item.status in COUNTED_STATUSES
        ]

    def _card_text(self, exercise: Exercise, subject_code: str, type_code: str) -> str:
        try:
            module = self.registry.handler(subject_code, type_code)
        except KeyError:
            body = exercise.body
            return str(body.get("question") or body.get("text") or "")
        return module.render(exercise).text

    def _title(
        self, exercise: Exercise | None, subject_code: str, type_code: str
    ) -> str:
        if exercise is None:
            return ""
        text = self._card_text(exercise, subject_code, type_code)
        text = " ".join(text.split())
        return text if len(text) <= TITLE_LIMIT else text[: TITLE_LIMIT - 1] + "…"


def _state(status: AssignmentStatus) -> str:
    if status == AssignmentStatus.ISSUED:
        return TODO
    if status == AssignmentStatus.DONE:
        return DONE
    if status == AssignmentStatus.NOT_DONE:
        return NOT_DONE
    return CHECKING


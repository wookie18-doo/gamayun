import uuid
from collections.abc import Sequence
from functools import partial

from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.dal.checking_query import CheckingQuery
from app.dal.exercise_query import ExerciseQuery
from app.dal.week_query import WeekQuery
from app.db.sql.models.enums import AssignmentStatus, VerdictResult, VerdictSource
from app.db.sql.models.submission import Verdict
from app.db.sql.models.week import Assignment
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.after_commit import register_after_commit
from app.services.checking.ports import ReviewNotifier
from app.services.dto.checking import (
    AssignmentResultDTO,
    ResultInput,
    ReviewItemDTO,
    VerdictDTO,
)
from app.services.errors import ConflictError, NotFoundError, ValidationError
from app.services.permissions import Perm
from app.services.planning.fsm import ensure_assignment_transition
from app.services.planning.mapper import WeekMapper
from app.services.progress_service import ProgressService

_FINAL_RESULTS = (VerdictResult.DONE, VerdictResult.NOT_DONE)
_TO_STATUS = {
    VerdictResult.DONE: AssignmentStatus.DONE,
    VerdictResult.NOT_DONE: AssignmentStatus.NOT_DONE,
}
_FROM_AI = {
    VerdictResult.CORRECT: VerdictResult.DONE,
    VerdictResult.INCORRECT: VerdictResult.NOT_DONE,
}
_ATTENTION_RESULTS = (VerdictResult.INCORRECT, VerdictResult.UNREADABLE)


class ReviewService:
    """
    The parent's side of checking: the queue and the final result.

    The AI only suggests; every task ends as ``done`` or ``not_done`` by a
    parent's verdict. The child learns the result after the commit.
    """

    def __init__(
        self, session: AsyncSession, *, notifier: ReviewNotifier | None = None
    ) -> None:
        self.session = session
        self.notifier = notifier
        self.queries = CheckingQuery(session)
        self.weeks = WeekQuery(session)
        self.exercises = ExerciseQuery(session)
        self.access = AccessService(session)
        self.mapper = WeekMapper(session)
        self.progress = ProgressService(session)

    async def queue(
        self, actor: Actor, child_id: uuid.UUID | None = None
    ) -> list[ReviewItemDTO]:
        """
        List the tasks waiting for the parent, the doubtful ones first.

        :param actor: parent of the family.
        :param child_id: keep only this child's tasks.
        :raises NotFoundError: if the actor has no family.
        :return: items ordered by attention, then by upload time.
        """
        family_id = await self._family(actor)
        await self.access.require(actor, family_id, Perm.REVIEW_VERDICT)
        assignments = await self.queries.awaiting(family_id, child_id)
        if not assignments:
            return []
        ids = [item.id for item in assignments]
        cards = {
            dto.id: dto for dto in await self.mapper.assignments(assignments)
        }
        submissions = await self.queries.latest_submissions(ids)
        verdicts = await self.queries.latest_ai_verdicts(ids)
        names = await self.queries.first_names({item.child_id for item in assignments})
        items: list[ReviewItemDTO] = []
        for assignment in assignments:
            card = cards[assignment.id]
            submission = submissions.get(assignment.id)
            files = await self.queries.files(submission.id) if submission else []
            ai = verdicts.get(assignment.id)
            items.append(
                ReviewItemDTO(
                    assignment_id=assignment.id,
                    week_id=assignment.week_id,
                    child_id=assignment.child_id,
                    child_name=names.get(assignment.child_id, ""),
                    subject_code=card.subject_code,
                    task_type_code=card.task_type_code,
                    exercise=card.exercise,
                    submission_id=submission.id if submission else None,
                    kind=submission.kind if submission else None,
                    file_keys=[file.storage_key for file in files],
                    transcript=" ".join(
                        file.transcript for file in files if file.transcript
                    )
                    or None,
                    ai=_verdict_dto(ai) if ai else None,
                    needs_attention=self._needs_attention(ai),
                    submitted_at=submission.created_at if submission else None,
                )
            )
        items.sort(
            key=lambda item: (
                not item.needs_attention,
                item.submitted_at is None,
                item.submitted_at,
            )
        )
        return items

    async def confirm_ai(
        self, actor: Actor, assignment_ids: Sequence[uuid.UUID]
    ) -> list[AssignmentResultDTO]:
        """
        Trust the AI verdicts: correct becomes done, incorrect not done.

        All or nothing: a task without a usable AI verdict stops the batch.

        :param actor: parent of the family.
        :param assignment_ids: tasks to confirm.
        :raises NotFoundError: if a task is not in the actor's family.
        :raises ConflictError: if a task is not waiting for a parent.
        :raises ValidationError: if a task has no confirmable AI verdict.
        :return: the results written.
        """
        family_id = await self._family(actor)
        await self.access.require(actor, family_id, Perm.REVIEW_VERDICT)
        ids = list(dict.fromkeys(assignment_ids))
        verdicts = await self.queries.latest_ai_verdicts(ids)
        unusable = [
            str(assignment_id)
            for assignment_id in ids
            if verdicts.get(assignment_id) is None
            or verdicts[assignment_id].result not in _FROM_AI
        ]
        if unusable:
            raise ValidationError(f"no confirmable AI verdict for: {', '.join(unusable)}")
        results = []
        for assignment_id in ids:
            result = _FROM_AI[verdicts[assignment_id].result]
            results.append(
                await self._decide(
                    actor, family_id, assignment_id, ResultInput(result=result)
                )
            )
        self._notify(ids)
        return results

    async def set_result(
        self, actor: Actor, assignment_id: uuid.UUID, data: ResultInput
    ) -> AssignmentResultDTO:
        """
        Set the parent's own result for a task, or correct an earlier one.

        :param actor: parent of the family.
        :param assignment_id: task id.
        :param data: ``done`` or ``not_done``, an optional mark and comment.
        :raises NotFoundError: if the task is not in the actor's family.
        :raises ConflictError: if the task has not been handed in yet.
        :raises ValidationError: if the result is not ``done``/``not_done``.
        :return: the stored result.
        """
        family_id = await self._family(actor)
        await self.access.require(actor, family_id, Perm.REVIEW_VERDICT)
        result = await self._decide(actor, family_id, assignment_id, data)
        self._notify([assignment_id])
        return result

    async def _decide(
        self,
        actor: Actor,
        family_id: uuid.UUID,
        assignment_id: uuid.UUID,
        data: ResultInput,
    ) -> AssignmentResultDTO:
        if data.result not in _FINAL_RESULTS:
            raise ValidationError("the result must be done or not_done")
        assignment = await self._own(assignment_id, family_id)
        previous = _previous_result(assignment)
        target = _TO_STATUS[data.result]
        if assignment.status not in (
            AssignmentStatus.AWAITING_PARENT,
            AssignmentStatus.DONE,
            AssignmentStatus.NOT_DONE,
        ):
            raise ConflictError("the task has not been handed in for review")
        if assignment.status != target:
            ensure_assignment_transition(assignment.status, target)
        await self.queries.clear_final(assignment.id)
        submission = (await self.queries.latest_submissions([assignment.id])).get(
            assignment.id
        )
        verdict = await self.queries.add_verdict(
            assignment_id=assignment.id,
            submission_id=submission.id if submission else None,
            source=VerdictSource.PARENT,
            result=data.result,
            grade=data.grade,
            is_final=True,
            created_by=actor.user_id,
            comment=data.comment,
        )
        await self.session.refresh(verdict)
        assignment.status = target
        exercise = await self.exercises.get(assignment.exercise_id)
        await self.progress.apply(
            assignment.child_id,
            exercise.topic_id if exercise is not None else None,
            previous,
            data.result,
        )
        await self.session.flush()
        return AssignmentResultDTO(
            assignment_id=assignment.id,
            status=assignment.status,
            verdict=_verdict_dto(verdict),
        )

    async def _own(self, assignment_id: uuid.UUID, family_id: uuid.UUID) -> Assignment:
        assignment = await self.weeks.get_assignment(assignment_id, for_update=True)
        if assignment is None:
            raise NotFoundError("assignment")
        week = await self.weeks.get(assignment.week_id)
        if week is None or week.family_id != family_id:
            raise NotFoundError("assignment")
        return assignment

    @staticmethod
    def _needs_attention(ai: Verdict | None) -> bool:
        if ai is None:
            return False
        low = ai.confidence is None or ai.confidence < settings.ai_low_confidence
        return low or ai.result in _ATTENTION_RESULTS

    def _notify(self, assignment_ids: Sequence[uuid.UUID]) -> None:
        if self.notifier is not None:
            register_after_commit(
                self.session,
                partial(self.notifier.result_ready, list(assignment_ids)),
            )

    @staticmethod
    async def _family(actor: Actor) -> uuid.UUID:
        if actor.family_id is None:
            raise NotFoundError("family")
        return actor.family_id

    async def confirm_submission(
        self, actor: Actor, submission_id: uuid.UUID
    ) -> list[AssignmentResultDTO]:
        """
        Trust the AI on every task of a submission that still waits.

        :param actor: parent of the family.
        :param submission_id: submission id.
        :raises NotFoundError: if the submission is not in the actor's family.
        :raises ValidationError: if a waiting task has no confirmable verdict.
        :return: the results written; empty if nothing waits any more.
        """
        family_id = await self._family(actor)
        await self.access.require(actor, family_id, Perm.REVIEW_VERDICT)
        submission = await self.queries.get(submission_id)
        if submission is None or submission.family_id != family_id:
            raise NotFoundError("submission")
        waiting = []
        for assignment_id in await self.queries.assignment_ids(submission_id):
            assignment = await self.weeks.get_assignment(assignment_id)
            if assignment is not None and (
                assignment.status == AssignmentStatus.AWAITING_PARENT
            ):
                waiting.append(assignment_id)
        if not waiting:
            return []
        return await self.confirm_ai(actor, waiting)


def _previous_result(assignment: Assignment) -> VerdictResult | None:
    if assignment.status == AssignmentStatus.DONE:
        return VerdictResult.DONE
    if assignment.status == AssignmentStatus.NOT_DONE:
        return VerdictResult.NOT_DONE
    return None


def _verdict_dto(verdict: Verdict) -> VerdictDTO:
    return VerdictDTO(
        id=verdict.id,
        assignment_id=verdict.assignment_id,
        submission_id=verdict.submission_id,
        source=verdict.source,
        result=verdict.result,
        grade=verdict.grade,
        confidence=verdict.confidence,
        is_final=verdict.is_final,
        comment=verdict.comment,
        details=verdict.details,
        created_at=verdict.created_at,
    )

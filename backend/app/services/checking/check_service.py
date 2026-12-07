import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from functools import partial

from loguru import logger
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.dal.checking_query import CheckingQuery
from app.dal.exercise_query import ExerciseQuery
from app.dal.subject_query import SubjectQuery
from app.dal.week_query import WeekQuery
from app.db.sql.models.catalog import TaskType
from app.db.sql.models.enums import (
    AssignmentStatus,
    CheckMode,
    SubmissionKind,
    VerdictResult,
    VerdictSource,
)
from app.db.sql.models.exercise import Exercise
from app.db.sql.models.submission import SubmissionFile
from app.db.sql.models.week import Assignment
from app.libs.llm.protocol import LLMClient
from app.libs.storage.protocol import Storage
from app.services.actor import Actor
from app.services.after_commit import register_after_commit
from app.services.checking.ports import ReviewNotifier, Transcriber
from app.services.checking.schemas import VisionCheckResponse
from app.services.errors import PermissionDenied
from app.services.planning.fsm import ensure_assignment_transition
from app.services.subjects.math_check import PARTITION_ANSWER_FORMAT
from app.services.subjects.base import (
    CheckResult,
    ExtractedAnswer,
    SubjectModule,
    SubmissionInput,
)
from app.services.subjects.prompts import render_prompt
from app.services.subjects.registry import SubjectRegistry

MAX_PHOTOS = 12
_RESULTS = {
    "correct": VerdictResult.CORRECT,
    "incorrect": VerdictResult.INCORRECT,
    "unreadable": VerdictResult.UNREADABLE,
    "needs_parent": VerdictResult.NEEDS_PARENT,
}


@dataclass
class _Item:
    assignment: Assignment
    exercise: Exercise
    task_type: TaskType
    subject_code: str
    number: int


class CheckService:
    """
    AI checking of a submission; the parent always has the last word.

    Tasks of ``AUTO`` types are read by one vision call over all photos and
    compared by code; ``PARENT_ONLY`` tasks go straight to the parent;
    ``ASSISTED`` tasks use the module's own metrics. Work the AI cannot read
    goes to the parent marked as unhandled; the child is never asked to
    resend it.
    """

    def __init__(
        self,
        session: AsyncSession,
        storage: Storage,
        llm: LLMClient,
        registry: SubjectRegistry,
        *,
        transcriber: Transcriber | None = None,
        notifier: ReviewNotifier | None = None,
    ) -> None:
        self.session = session
        self.storage = storage
        self.llm = llm
        self.registry = registry
        self.transcriber = transcriber
        self.notifier = notifier
        self.queries = CheckingQuery(session)
        self.weeks = WeekQuery(session)
        self.exercises = ExerciseQuery(session)
        self.catalog = SubjectQuery(session)

    async def run(self, actor: Actor, submission_id: uuid.UUID) -> None:
        """
        Check the tasks of a submission that are still ``submitted``.

        Safe to run again: tasks that moved on are skipped.

        :param actor: the system actor.
        :param submission_id: submission id.
        :raises PermissionDenied: if the actor is not the system.
        """
        if not actor.is_system:
            raise PermissionDenied("only the system may check submissions")
        submission = await self.queries.get_for_update(submission_id)
        if submission is None:
            return
        items = await self._items(submission_id)
        if not items:
            return
        files = await self.queries.files(submission_id)
        if submission.kind == SubmissionKind.VOICE:
            await self._transcribe(files, items)
        auto = [item for item in items if item.task_type.check_mode == CheckMode.AUTO]
        extracted = await self._extract(submission.family_id, submission_id, auto, files)
        for item in items:
            outcome = await self._check_one(
                item, files, extracted.get(item.assignment.id)
            )
            if outcome is not None:
                await self._write_verdict(item, submission_id, outcome)
            ensure_assignment_transition(
                item.assignment.status, AssignmentStatus.AWAITING_PARENT
            )
            item.assignment.status = AssignmentStatus.AWAITING_PARENT
        await self.session.flush()
        self._notify(submission_id)

    async def rescue_stuck(self, actor: Actor, older_than: timedelta) -> int:
        """
        Hand tasks nobody managed to check to the parent.

        Tasks the AI should have read get a ``needs_parent`` verdict saying it
        did not handle them, so the parent knows to check them in full.

        :param actor: the system actor.
        :param older_than: age after which an unchecked submission is stuck.
        :raises PermissionDenied: if the actor is not the system.
        :return: number of tasks handed over.
        """
        if not actor.is_system:
            raise PermissionDenied("only the system may rescue submissions")
        rescued = 0
        for submission_id in await self.queries.stuck_submissions(older_than):
            for item in await self._items(submission_id):
                if item.task_type.check_mode == CheckMode.AUTO:
                    await self._write_unhandled(item, submission_id)
                item.assignment.status = AssignmentStatus.AWAITING_PARENT
                rescued += 1
            self._notify(submission_id)
        await self.session.flush()
        return rescued

    async def _items(self, submission_id: uuid.UUID) -> list[_Item]:
        ids = await self.queries.assignment_ids(submission_id)
        subjects = await self.catalog.subject_codes()
        result: list[_Item] = []
        for assignment_id in ids:
            assignment = await self.weeks.get_assignment(assignment_id, for_update=True)
            if assignment is None or assignment.status != AssignmentStatus.SUBMITTED:
                continue
            latest = (await self.queries.latest_submissions([assignment_id])).get(
                assignment_id
            )
            if latest is not None and latest.id != submission_id:
                continue
            exercise = await self.exercises.get(assignment.exercise_id)
            task_type = await self.catalog.get_task_type(assignment.task_type_id)
            if exercise is None or task_type is None:
                continue
            result.append(
                _Item(
                    assignment=assignment,
                    exercise=exercise,
                    task_type=task_type,
                    subject_code=subjects[assignment.subject_id],
                    number=len(result) + 1,
                )
            )
        return result

    async def _transcribe(
        self, files: Sequence[SubmissionFile], items: Sequence[_Item]
    ) -> None:
        if self.transcriber is None:
            return
        language = items[0].exercise.language.value
        for file in files:
            if file.transcript:
                continue
            audio = await self.storage.get(file.storage_key)
            file.transcript = await self.transcriber.transcribe(
                audio, language=language, mime=file.mime
            )

    async def _extract(
        self,
        family_id: uuid.UUID,
        submission_id: uuid.UUID,
        items: Sequence[_Item],
        files: Sequence[SubmissionFile],
    ) -> dict[uuid.UUID, ExtractedAnswer]:
        if not items:
            return {}
        tasks = []
        for item in items:
            module = self._module(item)
            card = module.render(item.exercise) if module is not None else None
            tasks.append(
                {
                    "assignment_id": item.assignment.id,
                    "number": item.number,
                    "subject": item.subject_code,
                    "text": card.text if card is not None else "",
                    "answer_format": _answer_format(item.task_type.code),
                }
            )
        images = [await self.storage.get(file.storage_key) for file in files[:MAX_PHOTOS]]
        response = await self.llm.complete_json(
            model=settings.llm_model_check,
            system=render_prompt("vision_check.md.j2", tasks=tasks),
            user="Read the solutions on the attached photos.",
            schema=VisionCheckResponse,
            images=images,
            purpose="check.submission",
            family_id=family_id,
            ref_id=submission_id,
        )
        known = {item.assignment.id for item in items}
        return {
            result.assignment_id: ExtractedAnswer(
                readable=result.readable,
                extracted_answer=result.extracted_answer,
                work_summary=result.work_summary,
                error_location=result.error_location,
                confidence=result.confidence,
            )
            for result in response.results
            if result.assignment_id in known
        }

    async def _check_one(
        self,
        item: _Item,
        files: Sequence[SubmissionFile],
        extracted: ExtractedAnswer | None,
    ) -> CheckResult | None:
        mode = item.task_type.check_mode
        module = self._module(item)
        if mode == CheckMode.PARENT_ONLY or module is None:
            return None
        if mode == CheckMode.AUTO:
            sub = SubmissionInput(
                assignment_id=item.assignment.id,
                exercise_id=item.exercise.id,
                extracted=extracted or ExtractedAnswer(readable=False),
            )
        else:
            sub = SubmissionInput(
                assignment_id=item.assignment.id,
                exercise_id=item.exercise.id,
                transcript=" ".join(file.transcript or "" for file in files).strip()
                or None,
            )
        return await module.check(item.exercise, sub)

    async def _write_verdict(
        self, item: _Item, submission_id: uuid.UUID, outcome: CheckResult
    ) -> None:
        details = {
            **outcome.details,
            "extracted_answer": outcome.extracted_answer,
            "work_summary": outcome.work_summary,
            "error_location": outcome.error_location,
        }
        if outcome.result == "unreadable":
            details["reason"] = "unreadable"
        verdict = await self.queries.add_verdict(
            assignment_id=item.assignment.id,
            submission_id=submission_id,
            source=VerdictSource.AI,
            result=_RESULTS[outcome.result],
            confidence=outcome.confidence,
            is_final=False,
            details=details,
        )
        logger.debug("ai verdict {} for {}", verdict.result, item.assignment.id)

    def _module(self, item: _Item) -> SubjectModule | None:
        try:
            return self.registry.handler(item.subject_code, item.task_type.code)
        except KeyError:
            logger.warning(
                "no module for {}/{}", item.subject_code, item.task_type.code
            )
            return None

    async def _write_unhandled(self, item: _Item, submission_id: uuid.UUID) -> None:
        await self.queries.add_verdict(
            assignment_id=item.assignment.id,
            submission_id=submission_id,
            source=VerdictSource.AI,
            result=VerdictResult.NEEDS_PARENT,
            confidence=None,
            is_final=False,
            details={"reason": "ai_not_available"},
        )

    def _notify(self, submission_id: uuid.UUID) -> None:
        if self.notifier is None:
            return
        register_after_commit(
            self.session, partial(self.notifier.awaiting_review, submission_id)
        )


def _answer_format(task_type_code: str) -> str:
    return PARTITION_ANSWER_FORMAT if task_type_code == "partition" else task_type_code


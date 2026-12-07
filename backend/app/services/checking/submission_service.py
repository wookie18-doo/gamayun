import uuid
from functools import partial

from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.checking_query import CheckingQuery
from app.dal.subject_query import SubjectQuery
from app.dal.week_query import WeekQuery
from app.db.sql.models.enums import AssignmentStatus, SubmissionKind
from app.libs.jobs.dispatcher import JobDispatcher
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.after_commit import register_after_commit
from app.services.dto.checking import SubmissionDTO, SubmitInput
from app.services.errors import ConflictError, NotFoundError, ValidationError
from app.services.permissions import Perm
from app.services.planning.fsm import ensure_assignment_transition

CHECK_JOB = "checking.check_submission"
_MIME_PREFIX = {SubmissionKind.PHOTO: "image/", SubmissionKind.VOICE: "audio/"}


class SubmissionService:
    """
    Business logic of a child handing in work.

    Only the child's own issued tasks can be submitted; photos and voice are
    never mixed. The check job is queued after the commit.
    """

    def __init__(self, session: AsyncSession, jobs: JobDispatcher) -> None:
        self.session = session
        self.jobs = jobs
        self.queries = CheckingQuery(session)
        self.weeks = WeekQuery(session)
        self.catalog = SubjectQuery(session)
        self.access = AccessService(session)

    async def submit(self, actor: Actor, data: SubmitInput) -> SubmissionDTO:
        """
        Store a submission and queue its check.

        :param actor: the child.
        :param data: tasks, files (already in storage) and their kind.
        :raises NotFoundError: if a task is not the child's own.
        :raises ConflictError: if a task is not ``issued``.
        :raises ValidationError: if files or tasks do not fit the kind.
        :return: the stored submission.
        """
        if actor.user_id is None or actor.family_id is None:
            raise NotFoundError("child")
        await self.access.require(
            actor, actor.family_id, Perm.SUBMISSION_CREATE_OWN
        )
        self._validate_files(data)
        ids = list(dict.fromkeys(data.assignment_ids))
        if data.kind == SubmissionKind.VOICE and (len(ids) != 1 or len(data.files) != 1):
            raise ValidationError("a voice submission covers one task with one file")
        assignments = []
        for assignment_id in ids:
            assignment = await self.weeks.get_assignment(assignment_id, for_update=True)
            if assignment is None or assignment.child_id != actor.user_id:
                raise NotFoundError("assignment")
            if assignment.status != AssignmentStatus.ISSUED:
                raise ConflictError("the task is not waiting for a solution")
            task_type = await self.catalog.get_task_type(assignment.task_type_id)
            if task_type is None:
                raise ValidationError("unknown task type")
            if task_type.submission_kind != data.kind:
                raise ValidationError(
                    f"this task is handed in as {task_type.submission_kind.value}"
                )
            assignments.append(assignment)
        submission = await self.queries.create(
            family_id=actor.family_id,
            child_id=actor.user_id,
            kind=data.kind,
            tg_message_id=data.tg_message_id,
        )
        for file in data.files:
            await self.queries.add_file(
                submission.id,
                storage_key=file.storage_key,
                mime=file.mime,
                tg_file_unique_id=file.tg_file_unique_id,
            )
        for assignment in assignments:
            await self.queries.add_item(submission.id, assignment.id)
            ensure_assignment_transition(assignment.status, AssignmentStatus.SUBMITTED)
            assignment.status = AssignmentStatus.SUBMITTED
        await self.session.flush()
        await self.session.refresh(submission)
        register_after_commit(
            self.session, partial(self.jobs.dispatch, CHECK_JOB, str(submission.id))
        )
        return SubmissionDTO(
            id=submission.id,
            child_id=submission.child_id,
            kind=submission.kind,
            assignment_ids=ids,
            file_keys=[file.storage_key for file in data.files],
            created_at=submission.created_at,
        )

    async def get(self, actor: Actor, submission_id: uuid.UUID) -> SubmissionDTO:
        """
        Read a submission of the actor's family.

        :param actor: a parent of the family.
        :param submission_id: submission id.
        :raises NotFoundError: if it is not in the actor's family.
        :return: the submission with its files.
        """
        if actor.family_id is None:
            raise NotFoundError("submission")
        await self.access.require(actor, actor.family_id, Perm.REVIEW_VERDICT)
        submission = await self.queries.get(submission_id)
        if submission is None or submission.family_id != actor.family_id:
            raise NotFoundError("submission")
        files = await self.queries.files(submission.id)
        return SubmissionDTO(
            id=submission.id,
            child_id=submission.child_id,
            kind=submission.kind,
            assignment_ids=await self.queries.assignment_ids(submission.id),
            file_keys=[file.storage_key for file in files if file.storage_key],
            created_at=submission.created_at,
        )

    @staticmethod
    def _validate_files(data: SubmitInput) -> None:
        prefix = _MIME_PREFIX[data.kind]
        if any(not file.mime.startswith(prefix) for file in data.files):
            raise ValidationError(f"files of a {data.kind.value} must be {prefix}*")

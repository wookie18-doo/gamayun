import uuid
from collections.abc import Collection
from datetime import timedelta
from typing import Any

from sqlalchemy import exists, func, update
from sqlalchemy.orm import aliased
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.sql.base_query import BaseQuery
from app.db.sql.models.enums import AssignmentStatus, VerdictSource
from app.db.sql.models.submission import (
    Submission,
    SubmissionFile,
    SubmissionItem,
    Verdict,
)
from app.db.sql.models.users import User
from app.db.sql.models.week import Assignment, Week


class CheckingQuery(BaseQuery[Submission]):
    """Submissions, their files and items, verdicts and the review queue."""

    _model = Submission

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def get_for_update(self, submission_id: uuid.UUID) -> Submission | None:
        """
        Fetch a submission and lock its row.

        :param submission_id: submission id.
        :return: the submission, or ``None``.
        """
        result = await self.session.exec(
            select(Submission)
            .where(Submission.id == submission_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return result.first()

    async def add_file(self, submission_id: uuid.UUID, **values: Any) -> SubmissionFile:
        """
        Add a file to a submission.

        :param submission_id: submission id.
        :param values: file fields.
        :return: the file row.
        """
        row = SubmissionFile(submission_id=submission_id, **values)
        self.session.add(row)
        await self.session.flush()
        return row

    async def add_item(
        self, submission_id: uuid.UUID, assignment_id: uuid.UUID
    ) -> SubmissionItem:
        """
        Link a task to a submission.

        :param submission_id: submission id.
        :param assignment_id: assignment id.
        :return: the item row.
        """
        row = SubmissionItem(submission_id=submission_id, assignment_id=assignment_id)
        self.session.add(row)
        await self.session.flush()
        return row

    async def add_verdict(self, **values: Any) -> Verdict:
        """
        Add a verdict.

        :param values: verdict fields.
        :return: the verdict row.
        """
        row = Verdict(**values)
        self.session.add(row)
        await self.session.flush()
        return row

    async def files(self, submission_id: uuid.UUID) -> list[SubmissionFile]:
        """
        List the files of a submission in upload order.

        :param submission_id: submission id.
        :return: file rows.
        """
        result = await self.session.exec(
            select(SubmissionFile)
            .where(SubmissionFile.submission_id == submission_id)
            .order_by(col(SubmissionFile.created_at), col(SubmissionFile.id))
        )
        return list(result.all())

    async def assignment_ids(self, submission_id: uuid.UUID) -> list[uuid.UUID]:
        """
        List the tasks a submission covers.

        :param submission_id: submission id.
        :return: assignment ids.
        """
        result = await self.session.exec(
            select(SubmissionItem.assignment_id).where(
                SubmissionItem.submission_id == submission_id
            )
        )
        return list(result.all())

    async def latest_submissions(
        self, assignment_ids: Collection[uuid.UUID]
    ) -> dict[uuid.UUID, Submission]:
        """
        Find the newest submission of each task.

        :param assignment_ids: assignment ids.
        :return: submission per assignment that has one.
        """
        if not assignment_ids:
            return {}
        result = await self.session.exec(
            select(SubmissionItem.assignment_id, Submission)
            .join(Submission, col(Submission.id) == col(SubmissionItem.submission_id))
            .where(col(SubmissionItem.assignment_id).in_(assignment_ids))
            .order_by(col(Submission.created_at))
        )
        latest: dict[uuid.UUID, Submission] = {}
        for assignment_id, submission in result.all():
            latest[assignment_id] = submission
        return latest

    async def latest_ai_verdicts(
        self, assignment_ids: Collection[uuid.UUID]
    ) -> dict[uuid.UUID, Verdict]:
        """
        Find the newest AI verdict of each task.

        :param assignment_ids: assignment ids.
        :return: verdict per assignment that has one.
        """
        if not assignment_ids:
            return {}
        result = await self.session.exec(
            select(Verdict)
            .where(
                col(Verdict.assignment_id).in_(assignment_ids),
                Verdict.source == VerdictSource.AI,
            )
            .order_by(col(Verdict.created_at))
        )
        latest: dict[uuid.UUID, Verdict] = {}
        for verdict in result.all():
            latest[verdict.assignment_id] = verdict
        return latest

    async def clear_final(self, assignment_id: uuid.UUID) -> None:
        """
        Mark earlier parent verdicts of a task as superseded.

        :param assignment_id: assignment id.
        """
        await self.session.exec(  # type: ignore[call-overload]
            update(Verdict)
            .where(
                col(Verdict.assignment_id) == assignment_id,
                col(Verdict.is_final).is_(True),
            )
            .values(is_final=False)
        )

    async def final_verdict(self, assignment_id: uuid.UUID) -> Verdict | None:
        """
        Fetch the parent's final verdict of a task.

        :param assignment_id: assignment id.
        :return: the verdict, or ``None``.
        """
        result = await self.session.exec(
            select(Verdict)
            .where(
                Verdict.assignment_id == assignment_id,
                col(Verdict.is_final).is_(True),
            )
            .order_by(col(Verdict.created_at).desc())
            .limit(1)
        )
        return result.first()

    async def awaiting(
        self, family_id: uuid.UUID, child_id: uuid.UUID | None = None
    ) -> list[Assignment]:
        """
        List the tasks waiting for a parent in a family.

        :param family_id: family id.
        :param child_id: keep only this child's tasks.
        :return: assignments in ``awaiting_parent``.
        """
        query = (
            select(Assignment)
            .join(Week, col(Week.id) == col(Assignment.week_id))
            .where(
                Week.family_id == family_id,
                Assignment.status == AssignmentStatus.AWAITING_PARENT,
            )
        )
        if child_id is not None:
            query = query.where(Assignment.child_id == child_id)
        result = await self.session.exec(query.order_by(col(Assignment.created_at)))
        return list(result.all())

    async def stuck_submissions(self, older_than: timedelta) -> list[uuid.UUID]:
        """
        Find submissions that still have unchecked tasks long after the upload.

        A task that was handed in again later belongs to the newer submission.

        :param older_than: minimum age of the submission, by the database clock.
        :return: submission ids.
        """
        later_item = aliased(SubmissionItem)
        later = aliased(Submission)
        result = await self.session.exec(
            select(Submission.id)
            .join(
                SubmissionItem,
                col(SubmissionItem.submission_id) == col(Submission.id),
            )
            .join(Assignment, col(Assignment.id) == col(SubmissionItem.assignment_id))
            .where(
                Assignment.status == AssignmentStatus.SUBMITTED,
                col(Submission.created_at) < func.now() - older_than,
                ~exists().where(
                    col(later_item.assignment_id) == col(SubmissionItem.assignment_id),
                    col(later.id) == col(later_item.submission_id),
                    col(later.created_at) > col(Submission.created_at),
                ),
            )
            .distinct()
        )
        return list(result.all())

    async def first_names(self, user_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, str]:
        """
        Look up the first names of users.

        :param user_ids: user ids.
        :return: first name per user id.
        """
        if not user_ids:
            return {}
        result = await self.session.exec(
            select(User.id, User.first_name).where(col(User.id).in_(user_ids))
        )
        return {user_id: name for user_id, name in result.all()}

    async def file_in_family(self, key: str, family_id: uuid.UUID) -> bool:
        """
        Tell whether a storage key is a file of one of the family's submissions.

        :param key: storage key.
        :param family_id: family id.
        :return: True if such a submission file exists.
        """
        result = await self.session.exec(
            select(SubmissionFile.id)
            .join(Submission, col(Submission.id) == col(SubmissionFile.submission_id))
            .where(Submission.family_id == family_id, SubmissionFile.storage_key == key)
            .limit(1)
        )
        return result.first() is not None

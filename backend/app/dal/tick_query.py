import uuid
from datetime import date, timedelta

from sqlalchemy import func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.sql.models.enums import AssignmentStatus, WeekStatus
from app.db.sql.models.family import ChildProfile, Family
from app.db.sql.models.role_based import Role
from app.db.sql.models.submission import SubmissionFile
from app.db.sql.models.users import User
from app.db.sql.models.week import Assignment, Week


class TickQuery:
    """Reads for the minute-by-minute planning tick and for maintenance."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def families(self) -> list[Family]:
        """
        List all families.

        :return: families by creation order.
        """
        result = await self.session.exec(
            select(Family).order_by(col(Family.created_at), col(Family.id))
        )
        return list(result.all())

    async def children(self, family_id: uuid.UUID) -> list[ChildProfile]:
        """
        List the profiles of the active children of a family.

        :param family_id: family id.
        :return: child profiles.
        """
        result = await self.session.exec(
            select(ChildProfile)
            .join(User, col(User.id) == col(ChildProfile.user_id))
            .join(Role, col(Role.id) == col(User.role_id))
            .where(
                User.family_id == family_id,
                Role.name == "child",
                col(User.is_active).is_(True),
            )
        )
        return list(result.all())

    async def finished_weeks(
        self, family_id: uuid.UUID, local_today: date
    ) -> list[Week]:
        """
        List sent weeks whose seven days are over.

        :param family_id: family id.
        :param local_today: today's date in the family's time zone.
        :return: weeks to close.
        """
        result = await self.session.exec(
            select(Week).where(
                Week.family_id == family_id,
                Week.status == WeekStatus.SENT,
                Week.starts_on <= local_today - timedelta(days=7),
            )
        )
        return list(result.all())

    async def open_tasks(self, child_id: uuid.UUID) -> int:
        """
        Count the tasks a child still has to hand in.

        :param child_id: child user id.
        :return: issued tasks of sent weeks.
        """
        result = await self.session.exec(
            select(func.count())
            .select_from(Assignment)
            .join(Week, col(Week.id) == col(Assignment.week_id))
            .where(
                Assignment.child_id == child_id,
                Assignment.status == AssignmentStatus.ISSUED,
                Week.status == WeekStatus.SENT,
            )
        )
        return int(result.one())

    async def expired_files(self, older_than: timedelta) -> list[SubmissionFile]:
        """
        List stored submission files past their retention time.

        :param older_than: minimum age by the database clock.
        :return: file rows that still point at a stored file.
        """
        result = await self.session.exec(
            select(SubmissionFile).where(
                SubmissionFile.storage_key != "",
                col(SubmissionFile.created_at) < func.now() - older_than,
            )
        )
        return list(result.all())

import uuid
from typing import Any

from sqlalchemy import delete
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.sql.base_query import BaseQuery
from app.db.sql.models.plan import PlanBookExclusion, PlanLanguage, PlanShare


class PlanQuery(BaseQuery[PlanShare]):
    """Reads and replaces a child's week plan rows."""

    _model = PlanShare

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def shares(self, child_id: uuid.UUID) -> list[PlanShare]:
        """
        List the share rows of a child's plan.

        :param child_id: child user id.
        :return: subject rows (no task type) and task type rows.
        """
        result = await self.session.exec(
            select(PlanShare)
            .where(PlanShare.child_id == child_id)
            .order_by(col(PlanShare.subject_id), col(PlanShare.task_type_id))
        )
        return list(result.all())

    async def languages(self, child_id: uuid.UUID) -> list[PlanLanguage]:
        """
        List the language share rows of a child's plan.

        :param child_id: child user id.
        :return: language rows.
        """
        result = await self.session.exec(
            select(PlanLanguage)
            .where(PlanLanguage.child_id == child_id)
            .order_by(col(PlanLanguage.subject_id), col(PlanLanguage.language))
        )
        return list(result.all())

    async def excluded_book_ids(self, child_id: uuid.UUID) -> list[uuid.UUID]:
        """
        List the books excluded from a child's selection.

        :param child_id: child user id.
        :return: book ids.
        """
        result = await self.session.exec(
            select(PlanBookExclusion.book_id).where(
                PlanBookExclusion.child_id == child_id
            )
        )
        return list(result.all())

    async def replace(
        self,
        child_id: uuid.UUID,
        shares: list[dict[str, Any]],
        languages: list[dict[str, Any]],
        excluded: list[uuid.UUID],
    ) -> None:
        """
        Replace the whole plan of a child.

        :param child_id: child user id.
        :param shares: field values of the new share rows.
        :param languages: field values of the new language rows.
        :param excluded: ids of the excluded books.
        """
        await self.session.exec(delete(PlanShare).where(col(PlanShare.child_id) == child_id))  # type: ignore[call-overload]
        await self.session.exec(delete(PlanLanguage).where(col(PlanLanguage.child_id) == child_id))  # type: ignore[call-overload]
        await self.session.exec(  # type: ignore[call-overload]
            delete(PlanBookExclusion).where(col(PlanBookExclusion.child_id) == child_id)
        )
        await self.session.flush()
        for values in shares:
            self.session.add(PlanShare(child_id=child_id, **values))
        for values in languages:
            self.session.add(PlanLanguage(child_id=child_id, **values))
        for book_id in excluded:
            self.session.add(PlanBookExclusion(child_id=child_id, book_id=book_id))
        await self.session.flush()

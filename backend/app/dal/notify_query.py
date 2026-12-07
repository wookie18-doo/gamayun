import uuid

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.sql.models.users import User
from app.db.sql.models.role_based import Role


class NotifyQuery:
    """Who should hear about an event in a family."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def parents(
        self, family_id: uuid.UUID, *, flag: str
    ) -> list[User]:
        """
        List the parents of a family that can and want to be notified.

        :param family_id: family id.
        :param flag: name of the user's boolean notification setting.
        :return: active owners and parents with a bound Telegram account.
        """
        result = await self.session.exec(
            select(User)
            .join(Role, col(Role.id) == col(User.role_id))
            .where(
                User.family_id == family_id,
                col(Role.name).in_(("owner", "parent")),
                col(User.is_active).is_(True),
                col(User.telegram_id).is_not(None),
                col(getattr(User, flag)).is_(True),
            )
            .order_by(col(User.created_at), col(User.id))
        )
        return list(result.all())

    async def child(self, child_id: uuid.UUID) -> User | None:
        """
        Fetch an active child who has Telegram bound.

        :param child_id: child user id.
        :return: the child, or ``None`` if it cannot be reached.
        """
        result = await self.session.exec(
            select(User).where(
                User.id == child_id,
                col(User.is_active).is_(True),
                col(User.telegram_id).is_not(None),
            )
        )
        return result.first()

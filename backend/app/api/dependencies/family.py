"""Dependency providers for family and child services."""

from fastapi import Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.api.dependencies.db import get_db_session
from app.services.child_service import ChildService
from app.services.family_service import FamilyService


def get_family_service(
    session: AsyncSession = Depends(get_db_session),
) -> FamilyService:
    """
    Build a :class:`~app.services.family_service.FamilyService`.

    :param session: asynchronous database session.
    :return: service instance.
    """
    return FamilyService(session)


def get_child_service(
    session: AsyncSession = Depends(get_db_session),
) -> ChildService:
    """
    Build a :class:`~app.services.child_service.ChildService`.

    :param session: asynchronous database session.
    :return: service instance.
    """
    return ChildService(session)

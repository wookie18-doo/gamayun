"""Dependency providers for the subject catalog."""

from fastapi import Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.api.dependencies.db import get_db_session
from app.services.subject_service import SubjectService


def get_subject_service(
    session: AsyncSession = Depends(get_db_session),
) -> SubjectService:
    """
    Build a :class:`~app.services.subject_service.SubjectService`.

    :param session: asynchronous database session.
    :return: service instance.
    """
    return SubjectService(session)

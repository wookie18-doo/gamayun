from loguru import logger
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.subject_query import SubjectQuery
from app.services.subjects.registry import SubjectRegistry


async def validate_subject_handlers(
    session: AsyncSession,
    registry: SubjectRegistry,
    strict_subjects: set[str] | None = None,
) -> None:
    """
    Fail if an enabled task type in the DB has no handler.

    :param session: DB session.
    :param registry: registered subject modules.
    :param strict_subjects: subjects whose gaps are errors; gaps of other
        subjects are only logged. ``None`` makes every subject strict.
    :raises RuntimeError: listing every strict task type without a handler.
    """
    rows = await SubjectQuery(session).enabled_task_types()
    if strict_subjects is None:
        registry.validate_against_db(rows)
        return
    registry.validate_against_db([r for r in rows if r[0] in strict_subjects])
    for subject, task_type in rows:
        if subject not in strict_subjects:
            try:
                registry.handler(subject, task_type)
            except KeyError:
                logger.warning("no subject handler for {}/{}", subject, task_type)

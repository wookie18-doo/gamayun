"""Read-only catalog lookups used by the startup handler check."""

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.sql.models.catalog import Subject, TaskType, Topic


class SubjectQuery:
    """Lookups over the ``subject`` and ``task_type`` tables."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def enabled_task_types(self) -> list[tuple[str, str]]:
        """
        List enabled task types of enabled subjects.

        :return: ``(subject_code, task_type_code)`` pairs.
        """
        rows = await self.session.exec(
            select(Subject.code, TaskType.code)
            .join(TaskType, col(TaskType.subject_id) == col(Subject.id))
            .where(col(Subject.is_enabled).is_(True))
            .where(col(TaskType.is_enabled).is_(True))
            .order_by(col(Subject.code), col(TaskType.code))
        )
        return [(subject, task_type) for subject, task_type in rows.all()]

    async def get_subject_by_code(self, code: str) -> Subject | None:
        """
        Fetch an enabled subject by its code.

        :param code: subject code, e.g. ``math``.
        :return: the subject, or ``None`` if unknown or disabled.
        """
        rows = await self.session.exec(
            select(Subject)
            .where(Subject.code == code)
            .where(col(Subject.is_enabled).is_(True))
        )
        return rows.first()

    async def subject_codes(self) -> dict[int, str]:
        """
        Map subject ids to codes.

        :return: ``{subject_id: code}``.
        """
        rows = await self.session.exec(select(Subject.id, Subject.code))
        return {pk: code for pk, code in rows.all() if pk is not None}

    async def task_type_codes(self) -> dict[int, str]:
        """
        Map task type ids to codes.

        :return: ``{task_type_id: code}``.
        """
        rows = await self.session.exec(select(TaskType.id, TaskType.code))
        return {pk: code for pk, code in rows.all() if pk is not None}

    async def topic_codes(self) -> dict[int, str]:
        """
        Map topic ids to codes.

        :return: ``{topic_id: code}``.
        """
        rows = await self.session.exec(select(Topic.id, Topic.code))
        return {pk: code for pk, code in rows.all() if pk is not None}

    async def task_type_ids(self, subject_id: int) -> dict[str, int]:
        """
        Map the enabled task type codes of a subject to ids.

        :param subject_id: subject id.
        :return: ``{code: task_type_id}``.
        """
        rows = await self.session.exec(
            select(TaskType.code, TaskType.id)
            .where(TaskType.subject_id == subject_id)
            .where(col(TaskType.is_enabled).is_(True))
        )
        return {code: pk for code, pk in rows.all() if pk is not None}

    async def topic_ids(self, subject_id: int) -> dict[str, int]:
        """
        Map the topic codes of a subject to ids.

        :param subject_id: subject id.
        :return: ``{code: topic_id}``.
        """
        rows = await self.session.exec(
            select(Topic.code, Topic.id).where(Topic.subject_id == subject_id)
        )
        return {code: pk for code, pk in rows.all() if pk is not None}

    async def list_enabled_subjects(self) -> list[Subject]:
        """
        List enabled subjects.

        :return: subjects ordered by code.
        """
        rows = await self.session.exec(
            select(Subject)
            .where(col(Subject.is_enabled).is_(True))
            .order_by(col(Subject.code))
        )
        return list(rows.all())

    async def list_enabled_task_types(self) -> list[TaskType]:
        """
        List enabled task types of all subjects.

        :return: task types ordered by id.
        """
        rows = await self.session.exec(
            select(TaskType)
            .where(col(TaskType.is_enabled).is_(True))
            .order_by(col(TaskType.id))
        )
        return list(rows.all())

    async def list_topics(self) -> list[Topic]:
        """
        List all topics.

        :return: topics ordered by id, parents before children.
        """
        rows = await self.session.exec(select(Topic).order_by(col(Topic.id)))
        return list(rows.all())

    async def get_task_type(self, task_type_id: int) -> TaskType | None:
        """
        Fetch a task type by id.

        :param task_type_id: task type id.
        :return: the task type, or ``None`` if unknown.
        """
        return await self.session.get(TaskType, task_type_id)

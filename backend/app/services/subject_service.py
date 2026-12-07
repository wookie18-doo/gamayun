from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.subject_query import SubjectQuery
from app.services.dto.subject import SubjectDTO, TaskTypeDTO, TopicDTO


class SubjectService:
    """
    Read-only view of the subject catalog.

    The catalog is the same for every family, so any authenticated member
    may read it and there is no permission check here.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.catalog = SubjectQuery(session)

    async def list(self) -> list[SubjectDTO]:
        """
        List enabled subjects with their enabled task types and topics.

        :return: subjects ordered by code.
        """
        subjects = await self.catalog.list_enabled_subjects()
        task_types = await self.catalog.list_enabled_task_types()
        topics = await self.catalog.list_topics()
        topic_codes = {topic.id: topic.code for topic in topics}
        return [
            SubjectDTO(
                code=subject.code,
                name=subject.name,
                task_types=[
                    TaskTypeDTO(
                        code=tt.code,
                        name=tt.name,
                        check_mode=tt.check_mode,
                        submission_kind=tt.submission_kind,
                        translatable=tt.translatable,
                    )
                    for tt in task_types
                    if tt.subject_id == subject.id
                ],
                topics=[
                    TopicDTO(
                        code=topic.code,
                        name=topic.name,
                        parent_code=(
                            topic_codes[topic.parent_id]
                            if topic.parent_id is not None
                            else None
                        ),
                    )
                    for topic in topics
                    if topic.subject_id == subject.id
                ],
            )
            for subject in subjects
        ]

import uuid
from collections.abc import Sequence

from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.exercise_query import ExerciseQuery
from app.dal.subject_query import SubjectQuery
from app.db.sql.models.exercise import Exercise
from app.services.dto.exercise import ExerciseDTO, answer_needs_input


class ExerciseMapper:
    """Builds exercise DTOs with catalog codes and media keys in few queries."""

    def __init__(self, session: AsyncSession) -> None:
        self.catalog = SubjectQuery(session)
        self.exercises = ExerciseQuery(session)

    async def to_dtos(self, exercises: Sequence[Exercise]) -> list[ExerciseDTO]:
        """
        Convert exercises to DTOs.

        :param exercises: ORM rows.
        :return: DTOs in the same order.
        """
        if not exercises:
            return []
        subjects = await self.catalog.subject_codes()
        task_types = await self.catalog.task_type_codes()
        topics = await self.catalog.topic_codes()
        media: dict[uuid.UUID, list[str]] = {}
        answer_media: dict[uuid.UUID, list[str]] = {}
        rows = await self.exercises.media.list_by_exercises([e.id for e in exercises])
        for row in rows:
            target = answer_media if row.is_answer else media
            target.setdefault(row.exercise_id, []).append(row.storage_key)
        return [
            ExerciseDTO(
                id=e.id,
                family_id=e.family_id,
                book_id=e.book_id,
                book_page_id=e.book_page_id,
                number_in_book=e.number_in_book,
                subject_code=subjects[e.subject_id],
                task_type_code=task_types[e.task_type_id],
                topic_code=topics[e.topic_id] if e.topic_id is not None else None,
                grade=e.grade,
                track=e.track,
                level=e.level,
                language=e.language,
                status=e.status,
                origin=e.origin,
                parent_exercise_id=e.parent_exercise_id,
                translation_of_id=e.translation_of_id,
                body=e.body,
                answer=e.answer,
                solution=e.solution,
                hints=list(e.hints),
                needs_answer=answer_needs_input(
                    e.answer, has_answer_media=e.id in answer_media
                ),
                media=media.get(e.id, []),
                answer_media=answer_media.get(e.id, []),
            )
            for e in exercises
        ]

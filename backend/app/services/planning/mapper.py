from collections.abc import Sequence

from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.exercise_query import ExerciseQuery
from app.dal.subject_query import SubjectQuery
from app.db.sql.models.enums import ExerciseOrigin
from app.db.sql.models.week import Assignment, Week
from app.services.content.mapper import ExerciseMapper
from app.services.dto.week import AssignmentDTO, ShortfallDTO, WeekDTO
from app.services.errors import NotFoundError


class WeekMapper:
    """Builds week and assignment DTOs with exercise cards in few queries."""

    def __init__(self, session: AsyncSession) -> None:
        self.exercises = ExerciseQuery(session)
        self.catalog = SubjectQuery(session)
        self.cards = ExerciseMapper(session)

    async def assignments(
        self, assignments: Sequence[Assignment]
    ) -> list[AssignmentDTO]:
        """
        Convert assignments to DTOs.

        :param assignments: ORM rows.
        :raises NotFoundError: if an exercise of an assignment is gone.
        :return: DTOs in the same order.
        """
        if not assignments:
            return []
        rows = await self.exercises.list_by_ids([item.exercise_id for item in assignments])
        cards = {
            card.id: card for card in await self.cards.to_dtos(rows)
        }
        rows_by_id = {row.id: row for row in rows}
        subjects = await self.catalog.subject_codes()
        types = await self.catalog.task_type_codes()
        result: list[AssignmentDTO] = []
        for item in assignments:
            card = cards.get(item.exercise_id)
            if card is None:
                raise NotFoundError("exercise")
            result.append(
                AssignmentDTO(
                    id=item.id,
                    week_id=item.week_id,
                    child_id=item.child_id,
                    position=item.position,
                    status=item.status,
                    locked=item.locked,
                    carried=item.carried_from_id is not None,
                    carried_from_id=item.carried_from_id,
                    translated=rows_by_id[item.exercise_id].origin
                    == ExerciseOrigin.TRANSLATED,
                    subject_code=subjects[item.subject_id],
                    task_type_code=types[item.task_type_id],
                    exercise=card,
                )
            )
        return result

    async def week(
        self,
        week: Week,
        assignments: Sequence[Assignment],
        shortfalls: Sequence[ShortfallDTO] = (),
    ) -> WeekDTO:
        """
        Convert a week with its assignments to a DTO.

        :param week: ORM row.
        :param assignments: the week's assignments in order.
        :param shortfalls: tasks the draft could not fill.
        :return: the DTO.
        """
        return WeekDTO(
            id=week.id,
            family_id=week.family_id,
            child_id=week.child_id,
            starts_on=week.starts_on,
            status=week.status,
            approved_by=week.approved_by,
            approved_at=week.approved_at,
            send_at=week.send_at,
            sent_at=week.sent_at,
            closed_at=week.closed_at,
            assignments=await self.assignments(assignments),
            shortfalls=list(shortfalls),
        )

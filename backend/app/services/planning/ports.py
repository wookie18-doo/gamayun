import uuid
from typing import Protocol

from app.services.actor import Actor
from app.services.dto.exercise import ExerciseDTO
from app.services.planning.planner import Slot


class SlotGenerator(Protocol):
    """Creates a new exercise for a slot the base cannot fill."""

    async def generate_for_slot(
        self, family_id: uuid.UUID, slot: Slot, note: str | None = None
    ) -> uuid.UUID | None:
        """
        Generate a candidate exercise for a slot.

        :param family_id: family that will own the exercise.
        :param slot: what the slot looks for.
        :param note: wish of the parent to pass to the generator.
        :return: id of the new exercise, or ``None`` if nothing came out.
        """
        ...


class ExerciseTranslator(Protocol):
    """Translates an exercise into another language."""

    async def translate_exercise(
        self,
        actor: Actor,
        exercise_id: uuid.UUID,
        language: str,
        *,
        family_id: uuid.UUID | None = None,
    ) -> ExerciseDTO:
        """
        Translate an exercise, reusing an existing translation.

        :param actor: who asks; the system actor needs ``family_id``.
        :param exercise_id: exercise to translate.
        :param language: target language code.
        :param family_id: owner of the translation for the system actor.
        :return: the translated exercise.
        """
        ...


class WeekNotifier(Protocol):
    """Tells people about week events; called after the transaction commits."""

    async def draft_ready(self, week_id: uuid.UUID) -> None:
        """
        Tell the parents a draft is waiting for approval.

        :param week_id: draft week.
        """
        ...

    async def week_sent(self, week_id: uuid.UUID) -> None:
        """
        Send the week list to the child.

        :param week_id: sent week.
        """
        ...

    async def week_closed(self, week_id: uuid.UUID) -> None:
        """
        Send the week summary to the child and the parents.

        :param week_id: closed week.
        """
        ...

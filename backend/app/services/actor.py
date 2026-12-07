from dataclasses import dataclass
from typing import Literal, Self
from uuid import UUID


@dataclass(frozen=True)
class Actor:
    """Who performs an action and through which channel."""

    user_id: UUID | None
    family_id: UUID | None
    via: Literal["api", "bot", "task"]

    @property
    def is_system(self) -> bool:
        """
        Check whether the actor is the system.

        :return: True if there is no user behind the actor.
        """
        return self.user_id is None

    @classmethod
    def system(cls) -> Self:
        """
        Build the system actor used by background tasks.

        :return: actor without user and family.
        """
        return cls(user_id=None, family_id=None, via="task")

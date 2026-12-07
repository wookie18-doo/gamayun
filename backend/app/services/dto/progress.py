import uuid
from datetime import date

from pydantic import BaseModel


class TopicLevelDTO(BaseModel):
    """A child's level in one topic."""

    subject_code: str
    topic_code: str
    topic_name: str
    level: int
    attempts: int
    correct: int


class ErrorTopicDTO(BaseModel):
    """A topic the child recently got wrong."""

    subject_code: str
    topic_code: str
    topic_name: str
    errors: int


class WeekProgressDTO(BaseModel):
    """How much of the latest sent week is done."""

    week_id: uuid.UUID
    starts_on: date
    total: int
    done: int
    not_done: int
    checking: int
    to_do: int
    carried: int


class ProgressDTO(BaseModel):
    """A child's progress: levels, typical errors and the current week."""

    child_id: uuid.UUID
    levels: list[TopicLevelDTO]
    error_topics: list[ErrorTopicDTO]
    week: WeekProgressDTO | None

from pydantic import BaseModel

from app.db.sql.models.enums import CheckMode, SubmissionKind


class TaskTypeDTO(BaseModel):
    """Task type of a subject."""

    code: str
    name: str
    check_mode: CheckMode
    submission_kind: SubmissionKind
    translatable: bool


class TopicDTO(BaseModel):
    """Node of a subject's topic tree."""

    code: str
    name: str
    parent_code: str | None


class SubjectDTO(BaseModel):
    """Subject with its enabled task types and topics."""

    code: str
    name: str
    task_types: list[TaskTypeDTO]
    topics: list[TopicDTO]

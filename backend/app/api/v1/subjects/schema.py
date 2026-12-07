from pydantic import BaseModel, ConfigDict

from app.db.sql.models.enums import CheckMode, SubmissionKind


class TaskTypeRead(BaseModel):
    """Represents a task type of a subject."""

    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    check_mode: CheckMode
    submission_kind: SubmissionKind
    translatable: bool


class TopicRead(BaseModel):
    """Represents a topic of a subject."""

    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    parent_code: str | None


class SubjectRead(BaseModel):
    """Represents a subject with its task types and topics."""

    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    task_types: list[TaskTypeRead]
    topics: list[TopicRead]

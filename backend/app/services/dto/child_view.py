import uuid
from datetime import date

from pydantic import BaseModel, Field

from app.db.sql.models.enums import ParentGrade, SubmissionKind


class SubjectProgressDTO(BaseModel):
    """How many tasks of a subject the child has handed in."""

    subject_code: str
    subject_name: str
    total: int
    handed_in: int


class ChildWeekDTO(BaseModel):
    """The child's current week as a list of subjects with a counter."""

    week_id: uuid.UUID
    starts_on: date
    total: int
    handed_in: int
    subjects: list[SubjectProgressDTO]


class TaskItemDTO(BaseModel):
    """One line of a subject's task list."""

    assignment_id: uuid.UUID
    number: int
    title: str
    state: str
    carried: bool


class ChildResultDTO(BaseModel):
    """What the child may see after a parent has decided."""

    done: bool
    comment: str | None = None
    grade: ParentGrade | None = None


class TaskViewDTO(BaseModel):
    """A task card for the child."""

    assignment_id: uuid.UUID
    week_id: uuid.UUID
    subject_code: str
    task_type_code: str
    kind: SubmissionKind
    text: str
    image_keys: list[str] = Field(default_factory=list)
    hint_count: int
    state: str
    carried: bool
    result: ChildResultDTO | None = None


class HintDTO(BaseModel):
    """One hint, shown on request."""

    index: int
    text: str
    has_more: bool


TODO = "todo"
CHECKING = "checking"
DONE = "done"
NOT_DONE = "not_done"

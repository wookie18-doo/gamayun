import pytest

from app.db.sql.models.enums import AssignmentStatus, WeekStatus
from app.services.errors import ConflictError
from app.services.planning.fsm import (
    ensure_assignment_transition,
    ensure_week_transition,
)


@pytest.mark.parametrize(
    ("source", "target"),
    [
        (WeekStatus.DRAFT, WeekStatus.SCHEDULED),
        (WeekStatus.DRAFT, WeekStatus.SENT),
        (WeekStatus.SCHEDULED, WeekStatus.DRAFT),
        (WeekStatus.SCHEDULED, WeekStatus.SENT),
        (WeekStatus.SENT, WeekStatus.CLOSED),
    ],
)
def test_allowed_week_transitions(source: WeekStatus, target: WeekStatus) -> None:
    """The spec's week transitions pass."""
    ensure_week_transition(source, target)


@pytest.mark.parametrize(
    ("source", "target"),
    [
        (WeekStatus.SENT, WeekStatus.DRAFT),
        (WeekStatus.CLOSED, WeekStatus.SENT),
        (WeekStatus.DRAFT, WeekStatus.CLOSED),
    ],
)
def test_forbidden_week_transitions(source: WeekStatus, target: WeekStatus) -> None:
    """Anything else is a conflict."""
    with pytest.raises(ConflictError):
        ensure_week_transition(source, target)


@pytest.mark.parametrize(
    ("source", "target"),
    [
        (AssignmentStatus.DRAFT, AssignmentStatus.APPROVED),
        (AssignmentStatus.APPROVED, AssignmentStatus.ISSUED),
        (AssignmentStatus.ISSUED, AssignmentStatus.SUBMITTED),
        (AssignmentStatus.SUBMITTED, AssignmentStatus.AWAITING_PARENT),
        (AssignmentStatus.AWAITING_PARENT, AssignmentStatus.DONE),
        (AssignmentStatus.AWAITING_PARENT, AssignmentStatus.NOT_DONE),
        (AssignmentStatus.DONE, AssignmentStatus.NOT_DONE),
        (AssignmentStatus.ISSUED, AssignmentStatus.CARRIED_OVER),
    ],
)
def test_allowed_assignment_transitions(
    source: AssignmentStatus, target: AssignmentStatus
) -> None:
    """The spec's assignment transitions pass."""
    ensure_assignment_transition(source, target)


@pytest.mark.parametrize(
    ("source", "target"),
    [
        (AssignmentStatus.SUBMITTED, AssignmentStatus.CARRIED_OVER),
        (AssignmentStatus.SUBMITTED, AssignmentStatus.ISSUED),
        (AssignmentStatus.AWAITING_PARENT, AssignmentStatus.CARRIED_OVER),
        (AssignmentStatus.NOT_DONE, AssignmentStatus.CARRIED_OVER),
        (AssignmentStatus.CARRIED_OVER, AssignmentStatus.ISSUED),
        (AssignmentStatus.ISSUED, AssignmentStatus.DONE),
    ],
)
def test_forbidden_assignment_transitions(
    source: AssignmentStatus, target: AssignmentStatus
) -> None:
    """Only ``issued`` carries over; a submission never goes back to the child."""
    with pytest.raises(ConflictError):
        ensure_assignment_transition(source, target)

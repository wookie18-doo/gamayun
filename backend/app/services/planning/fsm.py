from app.db.sql.models.enums import AssignmentStatus, WeekStatus
from app.services.errors import ConflictError

WEEK_TRANSITIONS: dict[WeekStatus, frozenset[WeekStatus]] = {
    WeekStatus.DRAFT: frozenset({WeekStatus.SCHEDULED, WeekStatus.SENT}),
    WeekStatus.SCHEDULED: frozenset({WeekStatus.DRAFT, WeekStatus.SENT}),
    WeekStatus.SENT: frozenset({WeekStatus.CLOSED}),
    WeekStatus.CLOSED: frozenset(),
}

_FINAL = frozenset({AssignmentStatus.DONE, AssignmentStatus.NOT_DONE})

ASSIGNMENT_TRANSITIONS: dict[AssignmentStatus, frozenset[AssignmentStatus]] = {
    AssignmentStatus.DRAFT: frozenset({AssignmentStatus.APPROVED, AssignmentStatus.ISSUED}),
    AssignmentStatus.APPROVED: frozenset({AssignmentStatus.DRAFT, AssignmentStatus.ISSUED}),
    AssignmentStatus.ISSUED: frozenset(
        {AssignmentStatus.SUBMITTED, AssignmentStatus.CARRIED_OVER}
    ),
    AssignmentStatus.SUBMITTED: frozenset({AssignmentStatus.AWAITING_PARENT}),
    AssignmentStatus.AWAITING_PARENT: _FINAL,
    AssignmentStatus.DONE: frozenset({AssignmentStatus.NOT_DONE}),
    AssignmentStatus.NOT_DONE: frozenset({AssignmentStatus.DONE}),
    AssignmentStatus.CARRIED_OVER: frozenset(),
}


def ensure_week_transition(source: WeekStatus, target: WeekStatus) -> None:
    """
    Check that a week may move from ``source`` to ``target``.

    :param source: current status.
    :param target: wanted status.
    :raises ConflictError: if the transition is not allowed.
    """
    if target not in WEEK_TRANSITIONS[source]:
        raise ConflictError(f"week cannot go from {source.value} to {target.value}")


def ensure_assignment_transition(
    source: AssignmentStatus, target: AssignmentStatus
) -> None:
    """
    Check that an assignment may move from ``source`` to ``target``.

    :param source: current status.
    :param target: wanted status.
    :raises ConflictError: if the transition is not allowed.
    """
    if target not in ASSIGNMENT_TRANSITIONS[source]:
        raise ConflictError(
            f"assignment cannot go from {source.value} to {target.value}"
        )

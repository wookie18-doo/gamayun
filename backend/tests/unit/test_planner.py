import random
from collections import Counter

from app.db.sql.models.enums import Grade, Language, Track
from app.services.planning.planner import (
    Cell,
    SubjectPlan,
    TopicInfo,
    allocate_cells,
    grade_up,
    plan_slots,
)

MATH, SPELLING, COPY, RETELL, DRAW = 1, 2, 3, 4, 5


def _plan(
    subject_id: int,
    percent: int,
    types: tuple[tuple[int, float], ...],
    *,
    olympiad: int = 0,
    languages: tuple[tuple[Language, int], ...] = ((Language.RU, 100),),
) -> SubjectPlan:
    return SubjectPlan(
        subject_id=subject_id,
        percent=percent,
        grade=Grade.G2,
        olympiad_percent=olympiad,
        languages=languages,
        task_types=types,
    )


def test_spec_example_cells() -> None:
    """20 tasks: 10 math, 5 spelling (2+1+1+1), 2, 2 and 1."""
    plans = [
        _plan(MATH, 50, ((10, 1.0),)),
        _plan(SPELLING, 25, ((21, 20), (22, 20), (23, 20), (24, 40))),
        _plan(COPY, 10, ((30, 1.0),)),
        _plan(RETELL, 10, ((40, 1.0),)),
        _plan(DRAW, 5, ((50, 1.0),)),
    ]
    cells = allocate_cells(20, plans)
    quotas = {(cell.subject_id, cell.task_type_id): cell.quota for cell in cells}
    assert quotas[(MATH, 10)] == 10
    assert [quotas[(SPELLING, t)] for t in (21, 22, 23, 24)] == [1, 1, 1, 2]
    assert quotas[(COPY, 30)] == 2
    assert quotas[(RETELL, 40)] == 2
    assert quotas[(DRAW, 50)] == 1
    assert sum(quotas.values()) == 20


def test_carried_tasks_take_places_in_their_cell() -> None:
    """Carried tasks fill the cell; an overfull cell gets no new task."""
    plan = _plan(MATH, 100, ((10, 1.0),))
    cell = Cell(MATH, 10, 3)
    rng = random.Random(1)  # noqa: S311
    assert len(plan_slots([plan], [cell], {(MATH, 10): 1}, {}, rng)) == 2
    assert plan_slots([plan], [cell], {(MATH, 10): 3}, {}, rng) == []
    assert plan_slots([plan], [cell], {(MATH, 10): 5}, {}, rng) == []


def test_olympiad_share_and_stars() -> None:
    """70% olympiad and a 20/60/20 level mix over ten slots."""
    plan = _plan(MATH, 100, ((10, 1.0),), olympiad=70)
    slots = plan_slots(
        [plan], [Cell(MATH, 10, 10)], {}, {}, random.Random(3)  # noqa: S311
    )
    assert len(slots) == 10
    assert sum(slot.track == Track.OLYMPIAD for slot in slots) == 7
    stars = [slot for slot in slots if slot.star]
    assert len(stars) == 2
    assert all(slot.grade == Grade.G3 for slot in stars)
    assert all(slot.grade == Grade.G2 for slot in slots if not slot.star)


def test_languages_are_split_by_share() -> None:
    """60/40 languages over ten slots give six and four."""
    plan = _plan(
        MATH, 100, ((10, 1.0),), languages=((Language.RU, 60), (Language.SL, 40))
    )
    slots = plan_slots(
        [plan], [Cell(MATH, 10, 10)], {}, {}, random.Random(5)  # noqa: S311
    )
    counts = Counter(slot.language for slot in slots)
    assert counts == {Language.RU: 6, Language.SL: 4}


def test_no_topic_more_than_twice() -> None:
    """Six slots over three topics use each topic at most twice."""
    plan = _plan(MATH, 100, ((10, 1.0),))
    topics = {MATH: [TopicInfo(1), TopicInfo(2), TopicInfo(3)]}
    slots = plan_slots(
        [plan], [Cell(MATH, 10, 6)], {}, topics, random.Random(9)  # noqa: S311
    )
    assert max(Counter(slot.topic_id for slot in slots).values()) == 2


def test_levels_follow_skill_and_stay_in_range() -> None:
    """Levels are the topic level plus -1/0/+1, clamped to 1..10."""
    plan = _plan(MATH, 100, ((10, 1.0),))
    topics = {MATH: [TopicInfo(1, level=10)]}
    slots = plan_slots(
        [plan], [Cell(MATH, 10, 5)], {}, topics, random.Random(2)  # noqa: S311
    )
    assert all(1 <= slot.level <= 10 for slot in slots)
    assert any(slot.level == 9 for slot in slots)


def test_error_topics_are_favoured() -> None:
    """A topic with recent errors is picked more often than a quiet one."""
    plan = _plan(MATH, 100, ((10, 1.0),))
    topics = {
        MATH: [
            TopicInfo(1, recent_errors=3, weeks_since_seen=1),
            TopicInfo(2, recent_errors=0, weeks_since_seen=1),
        ]
    }
    hits = Counter[int | None]()
    for seed in range(200):
        slots = plan_slots(
            [plan],
            [Cell(MATH, 10, 1)],
            {},
            topics,
            random.Random(seed),  # noqa: S311
        )
        hits[slots[0].topic_id] += 1
    assert hits[1] > hits[2]


def test_same_seed_same_slots() -> None:
    """The planner is deterministic for one random source."""
    plan = _plan(MATH, 100, ((10, 1.0),), olympiad=50)
    cells = [Cell(MATH, 10, 8)]
    first = plan_slots([plan], cells, {}, {}, random.Random(11))  # noqa: S311
    second = plan_slots([plan], cells, {}, {}, random.Random(11))  # noqa: S311
    assert first == second


def test_grade_up_stops_at_the_top() -> None:
    """The highest grade has no grade above it."""
    assert grade_up(Grade.G2) == Grade.G3
    assert grade_up(Grade.G11) == Grade.G11

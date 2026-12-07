import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.db.sql.models.enums import Grade, Language, Track
from app.services.planning.allocation import largest_remainder

LEVEL_MIN = 1
LEVEL_MAX = 10
DEFAULT_LEVEL = 3
MAX_PER_TOPIC = 2
ERROR_TOPIC_WEIGHT = 2.0
STALE_TOPIC_WEIGHT = 1.5
STALE_AFTER_WEEKS = 3
# share of slots a level below, on level and above (stars), in percent
LEVEL_MIX = (20, 60, 20)

CellKey = tuple[int, int]


@dataclass(frozen=True)
class SubjectPlan:
    """Plan of one subject: its share, grade, tracks, languages and types."""

    subject_id: int
    percent: int
    grade: Grade
    olympiad_percent: int
    languages: tuple[tuple[Language, int], ...]
    task_types: tuple[tuple[int, float], ...]


@dataclass(frozen=True)
class TopicInfo:
    """What the planner knows about a topic of a child."""

    topic_id: int
    level: int = DEFAULT_LEVEL
    recent_errors: int = 0
    weeks_since_seen: int | None = None


@dataclass(frozen=True)
class Cell:
    """A subject x task type cell with its weekly quota."""

    subject_id: int
    task_type_id: int
    quota: int


@dataclass(frozen=True)
class Slot:
    """One task the week still needs, described by what to look for."""

    subject_id: int
    task_type_id: int
    language: Language
    track: Track
    grade: Grade
    topic_id: int | None
    level: int
    star: bool


def allocate_cells(total: int, subjects: Sequence[SubjectPlan]) -> list[Cell]:
    """
    Split the weekly total into subject x task type cells.

    :param total: tasks per week.
    :param subjects: subject plans; their percents are the weights.
    :return: cells in subject and task type order, quotas summing to ``total``.
    """
    subject_quotas = largest_remainder(total, [item.percent for item in subjects])
    cells: list[Cell] = []
    for subject, quota in zip(subjects, subject_quotas, strict=True):
        type_quotas = largest_remainder(
            quota, [weight for _, weight in subject.task_types]
        )
        cells.extend(
            Cell(subject.subject_id, task_type_id, count)
            for (task_type_id, _), count in zip(
                subject.task_types, type_quotas, strict=True
            )
        )
    return cells


def grade_up(grade: Grade) -> Grade:
    """
    Return the next school grade, or the same one at the top.

    :param grade: current grade.
    :return: the grade above.
    """
    grades = list(Grade)
    index = grades.index(grade)
    return grades[min(index + 1, len(grades) - 1)]


def plan_slots(
    subjects: Sequence[SubjectPlan],
    cells: Sequence[Cell],
    carried: Mapping[CellKey, int],
    topics: Mapping[int, Sequence[TopicInfo]],
    rng: random.Random,
) -> list[Slot]:
    """
    Decide what the draft still needs, cell by cell.

    Carried-over tasks take places in their cell; when they fill it, no new
    task is added there.

    :param subjects: subject plans.
    :param cells: cell quotas from :func:`allocate_cells`.
    :param carried: tasks already in the week per (subject, task type).
    :param topics: topic info per subject id.
    :param rng: source of randomness, injected for tests.
    :return: slots to fill, in cell order.
    """
    by_subject = {item.subject_id: item for item in subjects}
    slots: list[Slot] = []
    for cell in cells:
        missing = max(0, cell.quota - carried.get((cell.subject_id, cell.task_type_id), 0))
        if missing:
            slots.extend(
                _cell_slots(
                    by_subject[cell.subject_id],
                    cell.task_type_id,
                    missing,
                    topics.get(cell.subject_id, ()),
                    rng,
                )
            )
    return slots


def _cell_slots(
    subject: SubjectPlan,
    task_type_id: int,
    count: int,
    topics: Sequence[TopicInfo],
    rng: random.Random,
) -> list[Slot]:
    languages = _expand(count, [(lang, pct) for lang, pct in subject.languages])
    olympiad = largest_remainder(
        count, [subject.olympiad_percent, 100 - subject.olympiad_percent]
    )[0]
    tracks = [Track.OLYMPIAD] * olympiad + [Track.REGULAR] * (count - olympiad)
    rng.shuffle(tracks)
    mix = largest_remainder(count, list(LEVEL_MIX))
    offsets = [-1] * mix[0] + [0] * mix[1] + [1] * mix[2]
    rng.shuffle(offsets)
    used: dict[int, int] = {}
    slots: list[Slot] = []
    for language, track, offset in zip(languages, tracks, offsets, strict=True):
        topic = _pick_topic(topics, used, rng)
        base = topic.level if topic is not None else DEFAULT_LEVEL
        star = offset > 0
        slots.append(
            Slot(
                subject_id=subject.subject_id,
                task_type_id=task_type_id,
                language=language,
                track=track,
                grade=grade_up(subject.grade) if star else subject.grade,
                topic_id=topic.topic_id if topic is not None else None,
                level=min(LEVEL_MAX, max(LEVEL_MIN, base + offset)),
                star=star,
            )
        )
    return slots


def _expand[T](count: int, weighted: Sequence[tuple[T, int]]) -> list[T]:
    parts = largest_remainder(count, [weight for _, weight in weighted])
    result: list[T] = []
    for (item, _), part in zip(weighted, parts, strict=True):
        result.extend([item] * part)
    return result


def _pick_topic(
    topics: Sequence[TopicInfo], used: dict[int, int], rng: random.Random
) -> TopicInfo | None:
    candidates = [item for item in topics if used.get(item.topic_id, 0) < MAX_PER_TOPIC]
    if not candidates:
        candidates = list(topics)
    if not candidates:
        return None
    weights = [_topic_weight(item) for item in candidates]
    chosen = rng.choices(candidates, weights=weights, k=1)[0]
    used[chosen.topic_id] = used.get(chosen.topic_id, 0) + 1
    return chosen


def _topic_weight(topic: TopicInfo) -> float:
    weight = 1.0
    if topic.recent_errors > 0:
        weight *= ERROR_TOPIC_WEIGHT
    if topic.weeks_since_seen is None or topic.weeks_since_seen >= STALE_AFTER_WEEKS:
        weight *= STALE_TOPIC_WEIGHT
    return weight

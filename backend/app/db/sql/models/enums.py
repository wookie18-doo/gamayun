import enum

import sqlalchemy as sa


class Grade(enum.StrEnum):
    """School grade; declaration order defines "grade is higher than"."""

    PRESCHOOL = "preschool"
    G1 = "g1"
    G2 = "g2"
    G3 = "g3"
    G4 = "g4"
    G5 = "g5"
    G6 = "g6"
    G7 = "g7"
    G8 = "g8"
    G9 = "g9"
    G10 = "g10"
    G11 = "g11"


class Language(enum.StrEnum):
    """Content language, ISO 639-1."""

    RU = "ru"
    SL = "sl"
    EN = "en"


def pg_enum[EnumT: enum.StrEnum](enum_cls: type[EnumT], name: str) -> sa.Enum:
    """
    Build a Postgres enum column type that stores member values.

    :param enum_cls: the ``StrEnum`` class.
    :param name: Postgres type name.
    :return: SQLAlchemy enum type.
    """
    return sa.Enum(
        enum_cls,
        name=name,
        values_callable=lambda cls: [member.value for member in cls],
    )


class Track(enum.StrEnum):
    """Difficulty track of a book or exercise."""

    REGULAR = "regular"
    OLYMPIAD = "olympiad"


class CheckMode(enum.StrEnum):
    """How submissions of a task type are checked."""

    AUTO = "auto"
    PARENT_ONLY = "parent_only"
    ASSISTED = "assisted"


class SubmissionKind(enum.StrEnum):
    """What a child sends to hand in a task."""

    PHOTO = "photo"
    VOICE = "voice"


class BookVisibility(enum.StrEnum):
    """Who can see and use a book."""

    FAMILY = "family"
    PUBLIC = "public"


class BookStatus(enum.StrEnum):
    """Import state of a book."""

    UPLOADED = "uploaded"
    IMPORTING = "importing"
    READY = "ready"
    FAILED = "failed"


class PageKind(enum.StrEnum):
    """Kind of content on a book page."""

    EXERCISES = "exercises"
    ANSWERS = "answers"
    THEORY = "theory"


class ExerciseStatus(enum.StrEnum):
    """Review state of an exercise."""

    CANDIDATE = "candidate"
    APPROVED = "approved"
    REJECTED = "rejected"


class ExerciseOrigin(enum.StrEnum):
    """How an exercise came to be."""

    BOOK = "book"
    GENERATED = "generated"
    EDITED = "edited"
    TRANSLATED = "translated"


class EmbeddingPurpose(enum.StrEnum):
    """What an embedded retelling text represents."""

    FULL = "full"
    SENTENCE = "sentence"


class WeekStatus(enum.StrEnum):
    """Lifecycle state of a week."""

    DRAFT = "draft"
    SCHEDULED = "scheduled"
    SENT = "sent"
    CLOSED = "closed"


class AssignmentStatus(enum.StrEnum):
    """Lifecycle state of an assignment."""

    DRAFT = "draft"
    APPROVED = "approved"
    ISSUED = "issued"
    SUBMITTED = "submitted"
    AWAITING_PARENT = "awaiting_parent"
    DONE = "done"
    NOT_DONE = "not_done"
    CARRIED_OVER = "carried_over"


class VerdictSource(enum.StrEnum):
    """Who produced a verdict."""

    AI = "ai"
    PARENT = "parent"


class VerdictResult(enum.StrEnum):
    """Outcome of a verdict: AI uses the first four, a parent the last two."""

    CORRECT = "correct"
    INCORRECT = "incorrect"
    UNREADABLE = "unreadable"
    NEEDS_PARENT = "needs_parent"
    DONE = "done"
    NOT_DONE = "not_done"


class ParentGrade(enum.StrEnum):
    """Parent mark for copybook, drawing and retelling tasks."""

    EXCELLENT = "excellent"
    GOOD = "good"
    AGAIN = "again"

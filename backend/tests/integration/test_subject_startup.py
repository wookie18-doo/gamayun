from collections.abc import Sequence
from typing import ClassVar, Literal

import pytest
from loguru import logger
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.sql.models.catalog import Subject
from app.db.sql.models.enums import CheckMode
from app.db.sql.models.exercise import Exercise
from app.db.sql.seed import TASK_TYPES
from app.services.subjects.base import (
    CheckResult,
    ExerciseBody,
    ExerciseDraft,
    GenerateRequest,
    SubjectModule,
    SubmissionInput,
    TaskCard,
)
from app.services.subjects.math import MathModule
from app.services.subjects.registry import SubjectRegistry
from app.services.subjects.startup import validate_subject_handlers


class _BaseStub:
    """Module whose code and kinds are set by ``make_stub``."""

    code: ClassVar[str]
    kinds: ClassVar[dict[str, type[ExerciseBody]]]
    submission_kind: ClassVar[Literal["photo", "voice"]] = "photo"
    check_mode: ClassVar[CheckMode] = CheckMode.PARENT_ONLY

    async def generate(self, req: GenerateRequest) -> ExerciseDraft:
        raise NotImplementedError

    def render(self, exercise: Exercise) -> TaskCard:
        raise NotImplementedError

    async def check(self, exercise: Exercise, sub: SubmissionInput) -> CheckResult:
        raise NotImplementedError


def make_stub(code: str, kinds: Sequence[str]) -> SubjectModule:
    """Build a stub module class instance with the given code and kinds."""
    cls = type(
        f"Stub_{code}",
        (_BaseStub,),
        {"code": code, "kinds": dict.fromkeys(kinds, ExerciseBody)},
    )
    return cls()


async def test_only_math_fails_for_other_subjects(dbsession: AsyncSession) -> None:
    """Only math fails for other subjects."""
    registry = SubjectRegistry()
    registry.register(MathModule())

    with pytest.raises(RuntimeError) as info:
        await validate_subject_handlers(dbsession, registry)

    message = str(info.value)
    assert "spelling/anagram" in message
    assert "copybook/letter" in message
    assert "drawing/copy_picture" in message
    assert "retelling/retell" in message
    assert "math/" not in message


async def test_full_registry_passes(dbsession: AsyncSession) -> None:
    """Full registry passes."""
    registry = SubjectRegistry()
    registry.register(MathModule())
    others: dict[str, list[str]] = {}
    for subject, code, *_ in TASK_TYPES:
        if subject != "math":
            others.setdefault(subject, []).append(code)
    for subject, kinds in others.items():
        registry.register(make_stub(subject, kinds))

    await validate_subject_handlers(dbsession, registry)


async def test_disabled_subject_is_ignored(dbsession: AsyncSession) -> None:
    """Disabled subject is ignored."""
    subject = (
        await dbsession.exec(select(Subject).where(Subject.code == "retelling"))
    ).one()
    subject.is_enabled = False
    await dbsession.flush()
    registry = SubjectRegistry()
    registry.register(MathModule())
    registry.register(
        make_stub(
            "spelling", ["missing_letter", "missing_word", "anagram", "words_from_word"]
        )
    )
    registry.register(make_stub("copybook", ["letter", "joining", "word"]))
    registry.register(make_stub("drawing", ["copy_picture"]))

    await validate_subject_handlers(dbsession, registry)


async def test_strict_subjects_ignore_modules_not_written_yet(
    dbsession: AsyncSession,
) -> None:
    """Subjects without a module only produce warnings when not strict."""
    registry = SubjectRegistry()
    registry.register(MathModule())
    messages: list[str] = []
    sink_id = logger.add(lambda m: messages.append(str(m)), level="WARNING")
    try:
        await validate_subject_handlers(dbsession, registry, {"math"})
    finally:
        logger.remove(sink_id)

    text = "".join(messages)
    assert "spelling/anagram" in text
    assert "retelling/retell" in text
    assert "math/" not in text


async def test_strict_subject_with_gaps_still_fails(dbsession: AsyncSession) -> None:
    """A registered module that misses a task type fails the startup check."""
    registry = SubjectRegistry()
    registry.register(make_stub("math", ["numeric"]))

    with pytest.raises(RuntimeError) as info:
        await validate_subject_handlers(dbsession, registry, {"math"})

    message = str(info.value)
    assert "math/expression" in message
    assert "spelling/" not in message


def test_registry_codes_lists_registered_subjects() -> None:
    """The registry tells which subjects have a module."""
    registry = SubjectRegistry()
    registry.register(MathModule())

    assert registry.codes() == {"math"}

from collections.abc import Sequence
from typing import ClassVar, Literal

import pytest

from app.db.sql.models.enums import CheckMode
from app.db.sql.models.exercise import Exercise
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
from app.services.subjects.registry import (
    SubjectDeps,
    SubjectRegistry,
    build_default_registry,
)
from tests.fakes import FakeLLM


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


def _math_rows() -> list[tuple[str, str]]:
    return [("math", kind) for kind in MathModule.kinds]


def test_default_registry_has_math() -> None:
    """Default registry has math."""
    registry = build_default_registry(SubjectDeps(llm=FakeLLM()))

    assert isinstance(registry.get("math"), MathModule)
    assert registry.handler("math", "numeric") is registry.get("math")


def test_complete_registry_passes() -> None:
    """Complete registry passes."""
    registry = SubjectRegistry()
    registry.register(MathModule())

    registry.validate_against_db(_math_rows())


def test_missing_handlers_are_all_named() -> None:
    """Missing handlers are all named."""
    registry = SubjectRegistry()
    registry.register(MathModule())
    rows = [*_math_rows(), ("spelling", "anagram"), ("math", "unknown_kind")]

    with pytest.raises(RuntimeError) as info:
        registry.validate_against_db(rows)

    message = str(info.value)
    assert "spelling/anagram" in message
    assert "math/unknown_kind" in message
    assert "math/numeric" not in message


def test_disabled_rows_are_not_passed_so_extra_kinds_are_fine() -> None:
    """Disabled rows are not passed so extra kinds are fine."""
    registry = SubjectRegistry()
    registry.register(make_stub("spelling", ("anagram", "extra")))

    registry.validate_against_db([("spelling", "anagram")])


def test_duplicate_registration_rejected() -> None:
    """Duplicate registration rejected."""
    registry = SubjectRegistry()
    registry.register(MathModule())

    with pytest.raises(ValueError, match="math"):
        registry.register(MathModule())


def test_unknown_lookups_raise_key_error() -> None:
    """Unknown lookups raise key error."""
    registry = SubjectRegistry()
    registry.register(MathModule())

    with pytest.raises(KeyError):
        registry.get("spelling")
    with pytest.raises(KeyError):
        registry.handler("math", "nope")

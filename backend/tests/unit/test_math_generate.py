# ruff: noqa: S311, RUF001  # seeded Random and Cyrillic text are intentional
import random
from typing import Any

import pytest

from app.config.settings import LLMSettings
from app.db.sql.models.enums import Grade, Language, Track
from app.services.errors import (
    GenerationRejected,
    ServiceUnavailableError,
    ValidationError,
)
from app.services.subjects.base import GenerateRequest
from app.services.subjects.math import MathModule
from app.services.subjects.math_templates import TemplateDraft, generate_template
from app.services.subjects.registry import SubjectDeps, build_default_registry
from tests.fakes import FakeLLM

_SETTINGS = LLMSettings(llm_model_generate="gen-model", llm_model_check="chk-model")


def _req(kind: str, **kw: Any) -> GenerateRequest:
    params: dict[str, Any] = {
        "task_type_code": kind,
        "grade": Grade.G3,
        "track": Track.REGULAR,
        "level": 5,
        "language": Language.RU,
        "seed": 7,
    }
    return GenerateRequest(**{**params, **kw})


def _template(kind: str, variant: str | None = None) -> TemplateDraft:
    return generate_template(
        kind,
        random.Random(7),
        3,
        5,
        Track.REGULAR,
        language=Language.RU,
        variant=variant,
    )


def _echo(call: dict[str, Any]) -> dict[str, str]:
    return {"question": f"Сказка: {call['user']}"}


async def test_story_keeps_numbers_and_answer_comes_from_code() -> None:
    """The story is used and the stored answer is the computed one."""
    llm = FakeLLM(handler=_echo)
    module = MathModule(llm, _SETTINGS)
    template = _template("numeric", "chain")

    draft = await module.generate(_req("numeric", topic_code="chain"))

    assert draft.body == {"question": f"Сказка: {template.question_skeleton}"}
    assert draft.answer == template.answer
    assert draft.solution == "\n".join(template.solution_steps)
    assert (draft.level, draft.grade, draft.language) == (5, Grade.G3, Language.RU)
    assert [c["purpose"] for c in llm.calls] == ["math.story"]
    assert llm.calls[0]["model"] == "gen-model"


async def test_story_prompt_carries_note_hint_language_and_examples() -> None:
    """Parent note, hint, examples and language reach the prompt."""
    llm = FakeLLM(handler=_echo)
    req = _req(
        "combinatorics",
        note="про космос",
        hint="короткая история",
        examples=["Пример про ёжиков"],
    )

    await MathModule(llm, _SETTINGS).generate(req)

    system = llm.calls[0]["system"]
    for needle in ("про космос", "короткая история", "Пример про ёжиков", "ru"):
        assert needle in system
    for number in _template("combinatorics").required_numbers:
        assert number in system


async def test_story_cannot_change_the_answer() -> None:
    """Even a story claiming another answer leaves the stored answer alone."""
    template = _template("combinatorics")
    story = f"{template.question_skeleton} Ответ: 999999."
    llm = FakeLLM({"math.story": [{"question": story}]})

    draft = await MathModule(llm, _SETTINGS).generate(_req("combinatorics"))

    assert draft.answer == template.answer
    assert draft.answer != {"value": 999999}


async def test_story_without_numbers_is_retried_then_replaced_by_skeleton() -> None:
    """Two stories that lose numbers give the plain skeleton text."""
    template = _template("numeric", "between")
    bad = {"question": "Жила-была история без чисел."}
    llm = FakeLLM({"math.story": [bad, bad]})

    draft = await MathModule(llm, _SETTINGS).generate(
        _req("numeric", topic_code="between")
    )

    assert len(llm.calls) == 2
    assert draft.body["question"] == template.question_skeleton
    assert draft.answer == template.answer


async def test_story_retry_can_succeed() -> None:
    """A good second story is used."""
    template = _template("numeric", "between")
    good = {"question": f"Хорошая история. {template.question_skeleton}"}
    llm = FakeLLM({"math.story": [{"question": "без чисел"}, good]})

    draft = await MathModule(llm, _SETTINGS).generate(
        _req("numeric", topic_code="between")
    )

    assert len(llm.calls) == 2
    assert draft.body["question"] == good["question"]


async def test_story_number_inside_a_longer_number_does_not_count() -> None:
    """A fixed number must appear as a whole number."""
    template = _template("combinatorics", "handshakes")
    wrong = {"question": "Встретились 1" + template.required_numbers[0] + "0 друзей"}
    llm = FakeLLM({"math.story": [wrong, wrong]})

    draft = await MathModule(llm, _SETTINGS).generate(
        _req("combinatorics", topic_code="handshakes")
    )

    assert draft.body["question"] == template.question_skeleton


async def test_without_llm_the_skeleton_is_used() -> None:
    """A module built without a client still generates template kinds."""
    template = _template("geometry")

    draft = await MathModule(None, _SETTINGS).generate(_req("geometry"))

    assert draft.body["question"] == template.question_skeleton
    assert draft.body["figure"] == template.body["figure"]


@pytest.mark.parametrize("kind", ["expression", "partition"])
async def test_kinds_without_story_do_not_call_the_llm(kind: str) -> None:
    """Expression and partition bodies are fully computed."""
    llm = FakeLLM()
    template = _template(kind)

    draft = await MathModule(llm, _SETTINGS).generate(_req(kind))

    assert llm.calls == []
    assert draft.answer == template.answer
    assert MathModule.kinds[kind].model_validate(draft.body)


@pytest.mark.parametrize(
    "kind", ["numeric", "expression", "combinatorics", "partition", "geometry"]
)
async def test_draft_validates_against_the_kind_schemas(kind: str) -> None:
    """Body and answer fit the schemas of the kind."""
    draft = await MathModule(FakeLLM(handler=_echo), _SETTINGS).generate(_req(kind))

    assert MathModule.kinds[kind].model_validate(draft.body)
    assert draft.answer is not None
    assert MathModule.answers[kind].model_validate(draft.answer)
    assert draft.task_type_code == kind


async def test_same_seed_same_draft_and_unseeded_works() -> None:
    """A seed makes generation reproducible."""
    module = MathModule(None, _SETTINGS)

    first = await module.generate(_req("numeric"))
    second = await module.generate(_req("numeric"))
    unseeded = await module.generate(_req("numeric", seed=None))

    assert first == second
    assert unseeded.answer is not None


async def test_preschool_grade_uses_the_lowest_templates() -> None:
    """Grades outside 2..5 are clamped."""
    draft = await MathModule(None, _SETTINGS).generate(
        _req("numeric", grade=Grade.PRESCHOOL)
    )

    assert draft.grade == Grade.PRESCHOOL
    assert draft.answer is not None


async def test_unsupported_task_type_is_a_validation_error() -> None:
    """Unknown kinds are rejected."""
    with pytest.raises(ValidationError):
        await MathModule(None, _SETTINGS).generate(_req("poetry"))


_CANDIDATE = {
    "question": "Кто из двух друзей старше?",
    "answer_items": ["Аня", "Боря"],
    "solution": "Решение",
    "hints": ["Подумай"],
}


async def test_logic_agreement_gives_a_draft() -> None:
    """When the second model agrees, the candidate becomes the draft."""
    llm = FakeLLM(
        {
            "math.logic.generate": [_CANDIDATE],
            "math.logic.solve": [{"answer": "боря; аня", "solution": "..."}],
        }
    )

    draft = await MathModule(llm, _SETTINGS).generate(_req("logic", note="про друзей"))

    assert draft.body == {"question": _CANDIDATE["question"]}
    assert draft.answer == {"items": ["Аня", "Боря"]}
    assert draft.solution == "Решение"
    assert draft.hints == ["Подумай"]
    generate_call, solve_call = llm.calls
    assert generate_call["purpose"] == "math.logic.generate"
    assert "про друзей" in generate_call["system"]
    assert generate_call["model"] == "gen-model"
    assert solve_call["purpose"] == "math.logic.solve"
    assert solve_call["model"] == "chk-model"


async def test_logic_solver_does_not_see_the_answer() -> None:
    """The solving call gets only the question."""
    llm = FakeLLM(
        {
            "math.logic.generate": [_CANDIDATE],
            "math.logic.solve": [{"answer": "Аня; Боря"}],
        }
    )

    await MathModule(llm, _SETTINGS).generate(_req("logic"))

    solve_call = llm.calls[1]
    assert solve_call["user"] == _CANDIDATE["question"]
    assert "Аня" not in solve_call["system"] + solve_call["user"]
    assert "Решение" not in solve_call["system"] + solve_call["user"]


async def test_logic_text_answer_agreement() -> None:
    """Text answers agree after normalization."""
    candidate = {"question": "Что тяжелее?", "answer_text": "Ёж"}
    llm = FakeLLM(
        {"math.logic.generate": [candidate], "math.logic.solve": [{"answer": "еж."}]}
    )

    draft = await MathModule(llm, _SETTINGS).generate(_req("logic"))

    assert draft.answer == {"text": "Ёж"}


async def test_logic_mismatch_is_rejected() -> None:
    """A disagreeing second model rejects the generation."""
    llm = FakeLLM(
        {
            "math.logic.generate": [_CANDIDATE],
            "math.logic.solve": [{"answer": "Вера"}],
        }
    )

    with pytest.raises(GenerationRejected) as info:
        await MathModule(llm, _SETTINGS).generate(_req("logic"))

    assert isinstance(info.value, ValidationError)


async def test_logic_candidate_without_answer_is_rejected_before_solving() -> None:
    """A candidate with no usable answer never reaches the solver."""
    llm = FakeLLM({"math.logic.generate": [{"question": "Q?"}]})

    with pytest.raises(GenerationRejected):
        await MathModule(llm, _SETTINGS).generate(_req("logic"))

    assert [c["purpose"] for c in llm.calls] == ["math.logic.generate"]


async def test_logic_without_llm_is_unavailable() -> None:
    """Logic tasks need a client."""
    with pytest.raises(ServiceUnavailableError):
        await MathModule(None, _SETTINGS).generate(_req("logic"))


def test_default_registry_wires_the_llm_into_math() -> None:
    """build_default_registry hands the client to the math module."""
    llm = FakeLLM()

    module = build_default_registry(SubjectDeps(llm=llm)).get("math")

    assert isinstance(module, MathModule)
    assert module.llm is llm


async def test_a_partition_task_asks_for_a_picture_of_its_figure() -> None:
    """The child needs to see the figure, not only a grid of numbers."""
    draft = await MathModule(None, _SETTINGS).generate(_req("partition"))

    [spec] = draft.media
    assert spec.kind == "grid"
    assert spec.spec["cells"] == draft.body["cells"]


async def test_numbers_are_drawn_only_when_the_task_sums_them() -> None:
    """The sums variant shows cell values; the cutting variant is a plain shape."""
    module = MathModule(None, _SETTINGS)

    cut = await module.generate(_req("partition", topic_code="cut"))
    sums = await module.generate(_req("partition", topic_code="sums"))

    assert cut.media[0].spec["numbers"] is False
    assert sums.media[0].spec["numbers"] is True


async def test_other_task_types_ask_for_no_picture() -> None:
    """Only partition tasks carry a figure."""
    draft = await MathModule(None, _SETTINGS).generate(_req("expression"))

    assert draft.media == []


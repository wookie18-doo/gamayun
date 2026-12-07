import json
import uuid
from typing import ClassVar, Literal

import pytest
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.sql.models.enums import (
    CheckMode,
    ExerciseOrigin,
    ExerciseStatus,
    Grade,
    Language,
    Track,
)
from app.services.actor import Actor
from app.services.content.generation_service import GenerationService
from app.services.errors import (
    NotFoundError,
    PermissionDenied,
    ServiceUnavailableError,
    ValidationError,
)
from app.services.planning.planner import Slot
from app.services.subjects.base import (
    ExerciseAnswer,
    ExerciseBody,
    ExerciseDraft,
    GenerateRequest,
    MediaSpec,
)
from app.services.subjects.copybook import CopybookModule
from app.services.subjects.math import MathModule, NumericAnswer, NumericBody
from app.services.subjects.media import MediaMaker
from app.services.subjects.registry import SubjectRegistry
from tests.fakes import FakeLLM, FakeStorage
from tests.integration.content_factories import (
    make_exercise,
    subject_id_of,
    task_type_id_of,
)
from tests.integration.family_factories import actor_for, make_family


class _Renderer:
    def render(self, text: str, *, lines: int, language: str) -> bytes:
        return b"PNG"


class _SpyMath:
    """A math module that returns queued drafts and records its requests."""

    code: ClassVar[str] = "math"
    kinds: ClassVar[dict[str, type[ExerciseBody]]] = {"numeric": NumericBody}
    answers: ClassVar[dict[str, type[ExerciseAnswer]]] = {"numeric": NumericAnswer}
    submission_kind: ClassVar[Literal["photo", "voice"]] = "photo"
    check_mode: ClassVar[CheckMode] = CheckMode.AUTO

    def __init__(self, *drafts: ExerciseDraft | Exception) -> None:
        self.queue = list(drafts)
        self.requests: list[GenerateRequest] = []

    async def generate(self, req: GenerateRequest) -> ExerciseDraft:
        self.requests.append(req)
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def render(self, exercise):  # noqa: ANN001, ANN201
        from app.services.subjects.base import TaskCard

        return TaskCard(kind="math", text=str(exercise.body.get("question", "")))

    async def check(self, exercise, sub):  # noqa: ANN001, ANN201
        raise NotImplementedError


def _draft(question: str = "Сколько будет 2 + 3?", value: str = "5", **extra: object) -> ExerciseDraft:
    return ExerciseDraft(
        task_type_code="numeric",
        body={"question": question},
        answer={"value": value},
        solution="2 + 3 = 5",
        level=4,
        grade=Grade.G2,
        track=Track.REGULAR,
        language="ru",  # type: ignore[arg-type]
        **extra,  # type: ignore[arg-type]
    )


def _service(session: AsyncSession, *modules: object) -> tuple[GenerationService, FakeStorage]:
    registry = SubjectRegistry()
    for module in modules:
        registry.register(module)  # type: ignore[arg-type]
    storage = FakeStorage()
    return (
        GenerationService(session, registry, MediaMaker(storage, _Renderer())),
        storage,
    )


async def test_variant_copies_the_pattern_and_passes_examples(
    dbsession: AsyncSession,
) -> None:
    """The new candidate follows the seed; up to five approved siblings are examples."""
    fam = await make_family(dbsession)
    seed = await make_exercise(
        dbsession,
        fam.family.id,
        status=ExerciseStatus.APPROVED,
        grade=Grade.G2,
        level=4,
        body={"question": "Сколько будет 1 + 1?"},
    )
    for index in range(7):
        await make_exercise(
            dbsession,
            fam.family.id,
            status=ExerciseStatus.APPROVED,
            grade=Grade.G2,
            body={"question": f"Пример {index}"},
        )
    spy = _SpyMath(_draft())
    service, _ = _service(dbsession, spy)
    dto = await service.variant(
        actor_for(fam.parent), seed.id, hint="полегче", level_delta=-2
    )
    request = spy.requests[0]
    assert request.task_type_code == "numeric"
    assert request.grade == Grade.G2
    assert request.level == 2
    assert request.hint == "полегче"
    assert request.family_id == fam.family.id
    assert request.seed_exercise is not None
    assert request.seed_exercise.id == seed.id
    assert len(request.examples) == 5
    assert dto.status == ExerciseStatus.CANDIDATE
    assert dto.origin == ExerciseOrigin.GENERATED
    assert dto.parent_exercise_id == seed.id
    assert dto.family_id == fam.family.id
    assert dto.body == {"question": "Сколько будет 2 + 3?"}
    assert dto.answer == {"value": "5"}
    assert dto.subject_code == "math"


async def test_duplicates_are_retried_then_refused(dbsession: AsyncSession) -> None:
    """A draft equal to a visible exercise is retried; three in a row fail."""
    fam = await make_family(dbsession)
    seed = await make_exercise(
        dbsession,
        fam.family.id,
        status=ExerciseStatus.APPROVED,
        body={"question": "Сколько будет 2 + 3?"},
    )
    spy = _SpyMath(_draft(), _draft("Новый вопрос 4 + 4?", "8"))
    service, _ = _service(dbsession, spy)
    dto = await service.variant(actor_for(fam.parent), seed.id)
    assert dto.body == {"question": "Новый вопрос 4 + 4?"}
    assert len(spy.requests) == 2
    assert spy.requests[0].seed != spy.requests[1].seed
    again = _SpyMath(_draft(), _draft(), _draft())
    service, _ = _service(dbsession, again)
    with pytest.raises(ValidationError, match="duplicates"):
        await service.variant(actor_for(fam.parent), seed.id)


async def test_invalid_drafts_are_refused(dbsession: AsyncSession) -> None:
    """A body or answer that does not fit the schema is a validation error."""
    fam = await make_family(dbsession)
    seed = await make_exercise(dbsession, fam.family.id, status=ExerciseStatus.APPROVED)
    bad_body = _SpyMath(_draft().model_copy(update={"body": {"nope": 1}}))
    with pytest.raises(ValidationError, match="invalid"):
        await _service(dbsession, bad_body)[0].variant(actor_for(fam.parent), seed.id)
    bad_answer = _SpyMath(_draft().model_copy(update={"answer": {"value": "много"}}))
    with pytest.raises(ValidationError, match="invalid"):
        await _service(dbsession, bad_answer)[0].variant(
            actor_for(fam.parent), seed.id
        )


async def test_access_rules(dbsession: AsyncSession) -> None:
    """Children cannot generate, other families cannot see the pattern."""
    fam = await make_family(dbsession)
    other = await make_family(dbsession)
    seed = await make_exercise(dbsession, fam.family.id, status=ExerciseStatus.APPROVED)
    service, _ = _service(dbsession, _SpyMath(_draft()))
    with pytest.raises(PermissionDenied):
        await service.variant(actor_for(fam.child), seed.id)
    with pytest.raises(NotFoundError):
        await service.variant(actor_for(other.parent), seed.id)
    with pytest.raises(NotFoundError):
        await service.variant(Actor.system(), seed.id)


async def test_generate_for_slot_fills_or_gives_up(dbsession: AsyncSession) -> None:
    """The slot generator returns the new id, or None when generation fails."""
    fam = await make_family(dbsession)
    slot = Slot(
        subject_id=await subject_id_of(dbsession),
        task_type_id=await task_type_id_of(dbsession),
        language=Language.RU,
        track=Track.REGULAR,
        grade=Grade.G2,
        topic_id=None,
        level=4,
        star=False,
    )
    spy = _SpyMath(_draft(), ValidationError("no luck"))
    service, _ = _service(dbsession, spy)
    created = await service.generate_for_slot(fam.family.id, slot, "note")
    assert isinstance(created, uuid.UUID)
    assert spy.requests[0].note == "note"
    assert await service.generate_for_slot(fam.family.id, slot) is None


async def test_media_specs_are_drawn_and_stored(dbsession: AsyncSession) -> None:
    """A copybook draft's sample picture is drawn into storage with a media row."""
    fam = await make_family(dbsession)
    seed = await make_exercise(
        dbsession,
        fam.family.id,
        status=ExerciseStatus.APPROVED,
        subject_id=await subject_id_of(dbsession, "copybook"),
        task_type_id=await task_type_id_of(dbsession, "letter"),
        body={"text": "Аа", "lines": 2},
        answer=None,
    )
    service, storage = _service(dbsession, CopybookModule())
    dto = await service.variant(actor_for(fam.parent), seed.id)
    assert dto.subject_code == "copybook"
    assert dto.answer is None
    [key] = dto.media
    assert key == f"exercises/{fam.family.id}/{dto.id}/0.png"
    assert await storage.get(key) == b"PNG"


async def test_llm_failures_become_unavailable_and_leave_the_slot_open(
    dbsession: AsyncSession,
) -> None:
    """A failing LLM call is a domain error for users and a skipped slot for the planner."""
    from app.libs.llm.errors import LLMError
    from app.services.errors import ServiceUnavailableError

    fam = await make_family(dbsession)
    seed = await make_exercise(dbsession, fam.family.id, status=ExerciseStatus.APPROVED)
    service, _ = _service(dbsession, _SpyMath(LLMError("down"), LLMError("down")))
    with pytest.raises(ServiceUnavailableError):
        await service.variant(actor_for(fam.parent), seed.id)
    slot = Slot(
        subject_id=await subject_id_of(dbsession),
        task_type_id=await task_type_id_of(dbsession),
        language=Language.RU,
        track=Track.REGULAR,
        grade=Grade.G2,
        topic_id=None,
        level=4,
        star=False,
    )
    assert await service.generate_for_slot(fam.family.id, slot) is None



def _prompt_service(session: AsyncSession, llm: FakeLLM | None) -> GenerationService:
    registry = SubjectRegistry()
    registry.register(MathModule())
    registry.register(CopybookModule())
    return GenerationService(
        session, registry, MediaMaker(FakeStorage(), _Renderer()), llm=llm
    )


def _numeric(question: str, value: str | None = "5") -> dict[str, object]:
    return {
        "task_type_code": "numeric",
        "body": {"question": question},
        "answer": {"value": value} if value is not None else None,
        "solution": "2 + 3 = 5",
        "hints": ["Сложи числа"],
    }


async def test_from_prompt_stores_valid_items_and_drops_duplicates(
    dbsession: AsyncSession,
) -> None:
    """Valid items become candidates; an exact duplicate body is dropped."""
    fam = await make_family(dbsession)
    llm = FakeLLM(
        {
            "math.prompt": [
                {
                    "exercises": [
                        _numeric("Петя взял 2 яблока и 3 груши. Сколько всего?"),
                        _numeric("Петя взял 2 яблока и 3 груши. Сколько всего?"),
                        _numeric("Маша купила 4 шарика и 1 флажок. Сколько всего?"),
                    ]
                }
            ]
        }
    )

    dtos = await _prompt_service(dbsession, llm).from_prompt(
        actor_for(fam.parent),
        subject_code="math",
        prompt="Задачи про фрукты и покупки",
        count=5,
        grade=Grade.G2,
        track=Track.REGULAR,
        level=3,
        language=Language.RU,
    )

    assert len(dtos) == 2
    assert all(d.status == ExerciseStatus.CANDIDATE for d in dtos)
    assert all(d.origin == ExerciseOrigin.GENERATED for d in dtos)
    assert all(d.family_id == fam.family.id for d in dtos)
    assert dtos[0].answer == {"value": "5"}
    assert dtos[0].hints == ["Сложи числа"]
    call = llm.calls[0]
    assert call["user"] == "Задачи про фрукты и покупки"
    assert "Write exactly 5" in call["system"]
    assert "question" in json.dumps(call["schema"].model_json_schema())


async def test_from_prompt_rejects_media_only_subject(
    dbsession: AsyncSession,
) -> None:
    """Copybook needs rendered samples, so a prompt cannot produce it."""
    fam = await make_family(dbsession)

    with pytest.raises(ValidationError):
        await _prompt_service(dbsession, FakeLLM()).from_prompt(
            actor_for(fam.parent),
            subject_code="copybook",
            prompt="Пропись",
            count=1,
            grade=Grade.G1,
            track=Track.REGULAR,
            level=1,
            language=Language.RU,
        )


async def test_from_prompt_without_usable_items_is_a_validation_error(
    dbsession: AsyncSession,
) -> None:
    """An answer with nothing valid in it fails instead of returning nothing."""
    fam = await make_family(dbsession)
    llm = FakeLLM({"math.prompt": [{"exercises": []}]})

    with pytest.raises(ValidationError):
        await _prompt_service(dbsession, llm).from_prompt(
            actor_for(fam.parent),
            subject_code="math",
            prompt="Что-нибудь",
            count=2,
            grade=Grade.G2,
            track=Track.REGULAR,
            level=3,
            language=Language.RU,
        )


async def test_from_prompt_without_llm_is_unavailable(
    dbsession: AsyncSession,
) -> None:
    """Without a client the endpoint reports the service as unavailable."""
    fam = await make_family(dbsession)

    with pytest.raises(ServiceUnavailableError):
        await _prompt_service(dbsession, None).from_prompt(
            actor_for(fam.parent),
            subject_code="math",
            prompt="Что-нибудь",
            count=1,
            grade=Grade.G2,
            track=Track.REGULAR,
            level=3,
            language=Language.RU,
        )


async def test_the_figure_of_a_generated_task_is_stored_as_a_picture(
    dbsession: AsyncSession,
) -> None:
    """A draft that asks for a grid picture ends up with a stored PNG."""
    fam = await make_family(dbsession)
    seed = await make_exercise(
        dbsession, fam.family.id, status=ExerciseStatus.APPROVED, grade=Grade.G2
    )
    spec = MediaSpec(kind="grid", spec={"cells": [[1, 1, 1], [1, 1, 1]]})
    service, storage = _service(dbsession, _SpyMath(_draft(media=[spec])))

    dto = await service.variant(actor_for(fam.parent), seed.id)

    assert len(dto.media) == 1
    assert dto.answer_media == []
    assert (await storage.get(dto.media[0])).startswith(b"\x89PNG")


import uuid
from datetime import UTC, datetime

import pytest

from app.db.sql.models.enums import ExerciseOrigin, Grade, Language, Track
from app.db.sql.models.exercise import Exercise
from app.services.errors import ValidationError
from app.services.subjects.base import GenerateRequest, MediaSpec, SubmissionInput
from app.services.subjects.copybook import CopybookBody, CopybookModule
from app.services.subjects.drawing import DrawingBody, DrawingModule
from app.services.subjects.media import MediaMaker
from tests.fakes import FakeStorage

FAMILY = uuid.uuid4()


class _Renderer:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int, str]] = []

    def render(self, text: str, *, lines: int, language: str) -> bytes:
        self.calls.append((text, lines, language))
        return b"PNG"


def _request(kind: str, level: int = 3, language: Language = Language.RU, seed: int = 1) -> GenerateRequest:
    return GenerateRequest(
        task_type_code=kind,
        grade=Grade.G1,
        track=Track.REGULAR,
        level=level,
        language=language,
        seed=seed,
    )


def _exercise(body: dict, language: Language = Language.RU) -> Exercise:
    return Exercise(
        **{
            "id": uuid.uuid4(),
            "subject_id": 1,
            "task_type_id": 1,
            "grade": Grade.G1,
            "language": language,
            "origin": ExerciseOrigin.BOOK,
            "level": 1,
            "body": body,
            "hints": [],
            "created_at": datetime.now(UTC),
        }
    )


@pytest.mark.parametrize("kind", ["letter", "joining", "word"])
async def test_copybook_generates_content_and_a_sample_spec(kind: str) -> None:
    """Each kind gives a valid body, no answer and one sample picture spec."""
    draft = await CopybookModule().generate(_request(kind))
    body = CopybookBody.model_validate(draft.body)
    assert draft.answer is None
    assert [item.kind for item in draft.media] == ["copybook_sample"]
    assert draft.media[0].spec == {"text": body.text, "lines": body.lines, "language": "ru"}
    if kind == "letter":
        assert len(body.text) == 2
        assert body.text[0] == body.text[1].upper()
    if kind == "joining":
        assert len(body.text) == 2


async def test_copybook_is_deterministic_and_grows_with_level() -> None:
    """The same seed gives the same task; harder levels ask for more lines."""
    module = CopybookModule()
    assert await module.generate(_request("word", seed=5)) == await module.generate(
        _request("word", seed=5)
    )
    easy = await module.generate(_request("word", level=2))
    hard = await module.generate(_request("word", level=8))
    assert easy.body["lines"] == 2
    assert hard.body["lines"] == 3


async def test_copybook_rejects_unknown_kind_and_goes_to_the_parent() -> None:
    """Unknown kinds are refused; checking never judges handwriting."""
    module = CopybookModule()
    with pytest.raises(ValidationError):
        await module.generate(_request("poem"))
    result = await module.check(
        _exercise({"text": "Аа"}),
        SubmissionInput(assignment_id=uuid.uuid4(), exercise_id=uuid.uuid4()),
    )
    assert result.result == "needs_parent"


def test_copybook_render_names_text_and_lines() -> None:
    """The instruction follows the exercise language."""
    card = CopybookModule().render(_exercise({"text": "ма", "lines": 3}))
    assert card.text == "Напиши в тетради по образцу (3 стр.): ма"
    sl = CopybookModule().render(_exercise({"text": "ma", "lines": 2}, Language.SL))
    assert sl.text.startswith("Napiši v zvezek")


async def test_drawing_module_is_library_only() -> None:
    """Generation is refused; render and check work from the stored body."""
    module = DrawingModule()
    with pytest.raises(ValidationError, match="library"):
        await module.generate(_request("copy_picture"))
    body = DrawingBody(title="Кот").model_dump()
    assert module.render(_exercise(body)).text == "Кот\nНарисуй такой же рисунок на бумаге."
    custom = DrawingBody(title="Дом", instruction="Раскрась").model_dump()
    assert module.render(_exercise(custom)).text == "Дом\nРаскрась"
    assert (
        await module.check(
            _exercise(body),
            SubmissionInput(assignment_id=uuid.uuid4(), exercise_id=uuid.uuid4()),
        )
    ).result == "needs_parent"


async def test_media_maker_draws_and_stores_samples() -> None:
    """Each spec is drawn and stored under the exercise's key."""
    storage = FakeStorage()
    renderer = _Renderer()
    exercise_id = uuid.uuid4()
    spec = MediaSpec(kind="copybook_sample", spec={"text": "Аа", "lines": 2, "language": "ru"})
    stored = await MediaMaker(storage, renderer).make(FAMILY, exercise_id, [spec])
    assert [(item.position, item.mime) for item in stored] == [(0, "image/png")]
    key = f"exercises/{FAMILY}/{exercise_id}/0.png"
    assert stored[0].storage_key == key
    assert await storage.get(key) == b"PNG"
    assert renderer.calls == [("Аа", 2, "ru")]


@pytest.mark.parametrize(
    "spec",
    [
        MediaSpec(kind="other", spec={}),
        MediaSpec(kind="copybook_sample", spec={"text": " ", "lines": 2}),
        MediaSpec(kind="copybook_sample", spec={"text": "a", "lines": 99}),
    ],
)
async def test_media_maker_rejects_bad_specs(spec: MediaSpec) -> None:
    """Unknown kinds and nonsense specs are validation errors."""
    with pytest.raises(ValidationError):
        await MediaMaker(FakeStorage(), _Renderer()).make(FAMILY, uuid.uuid4(), [spec])

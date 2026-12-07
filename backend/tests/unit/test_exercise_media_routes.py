import uuid
from collections.abc import Sequence
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api.dependencies.actor import get_actor
from app.api.dependencies.content import get_exercise_service, get_file_links
from app.api.error_handlers import register_error_handlers
from app.api.v1.exercises.routes import router
from app.config.settings import settings
from app.db.sql.models.enums import (
    ExerciseOrigin,
    ExerciseStatus,
    Grade,
    Language,
    Track,
)
from app.services.actor import Actor
from app.services.dto.exercise import ExerciseDTO
from app.services.errors import ConflictError, ValidationError

_ID = uuid.uuid4()


def _dto(media: list[str], answer_media: list[str] | None = None) -> ExerciseDTO:
    return ExerciseDTO(
        id=_ID,
        family_id=None,
        book_id=None,
        book_page_id=None,
        number_in_book=None,
        subject_code="math",
        task_type_code="numeric",
        topic_code=None,
        grade=Grade.G1,
        track=Track.REGULAR,
        level=3,
        language=Language.RU,
        status=ExerciseStatus.CANDIDATE,
        origin=ExerciseOrigin.BOOK,
        parent_exercise_id=None,
        body={"question": "Q"},
        answer={"value": "4"},
        solution=None,
        hints=[],
        needs_answer=False,
        media=media,
        answer_media=answer_media or [],
    )


class _Links:
    async def urls_for(self, keys: Sequence[str]) -> list[str]:
        return [f"link://{key}" for key in keys]


class _Service:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.error: Exception | None = None

    async def replace_media(
        self, actor: Actor, exercise_id: uuid.UUID, files: Sequence[bytes]
    ) -> ExerciseDTO:
        self.calls.append(("replace", (exercise_id, list(files))))
        if self.error:
            raise self.error
        return _dto([f"k/{index}" for index, _ in enumerate(files)])

    async def clear_media(self, actor: Actor, exercise_id: uuid.UUID) -> ExerciseDTO:
        self.calls.append(("clear", exercise_id))
        if self.error:
            raise self.error
        return _dto([])

    async def replace_answer_media(
        self, actor: Actor, exercise_id: uuid.UUID, files: Sequence[bytes]
    ) -> ExerciseDTO:
        self.calls.append(("replace-answer", (exercise_id, list(files))))
        if self.error:
            raise self.error
        return _dto(["c/0"], answer_media=[f"a/{i}" for i, _ in enumerate(files)])

    async def clear_answer_media(
        self, actor: Actor, exercise_id: uuid.UUID
    ) -> ExerciseDTO:
        self.calls.append(("clear-answer", exercise_id))
        if self.error:
            raise self.error
        return _dto(["c/0"])


@pytest.fixture
def service() -> _Service:
    """A stub service that records its calls."""
    return _Service()


@pytest.fixture
async def client(service: _Service) -> Any:
    """An app with only the exercises router and stubbed dependencies."""
    application = FastAPI()
    register_error_handlers(application)
    application.include_router(router)
    application.dependency_overrides[get_actor] = lambda: Actor(
        user_id=uuid.uuid4(), family_id=uuid.uuid4(), via="api"
    )
    application.dependency_overrides[get_exercise_service] = lambda: service
    application.dependency_overrides[get_file_links] = _Links
    async with AsyncClient(
        transport=ASGITransport(application), base_url="http://test"
    ) as ac:
        yield ac


async def test_put_media_passes_the_files_in_order_and_returns_links(
    client: AsyncClient, service: _Service
) -> None:
    """Every part named files reaches the service in the order it was sent."""
    response = await client.put(
        f"/exercises/{_ID}/media",
        files=[
            ("files", ("a.png", b"first", "image/png")),
            ("files", ("b.jpg", b"second", "image/jpeg")),
        ],
    )

    assert response.status_code == 200
    assert service.calls == [("replace", (_ID, [b"first", b"second"]))]
    assert response.json()["media_urls"] == ["link://k/0", "link://k/1"]


async def test_put_media_without_files_is_a_validation_error(
    client: AsyncClient,
) -> None:
    """The files field is required."""
    response = await client.put(f"/exercises/{_ID}/media", data={"x": "1"})

    assert response.status_code == 422


async def test_put_media_reads_at_most_the_limit_plus_one_byte(
    client: AsyncClient, service: _Service, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An oversized file is cut so the service can refuse it without loading it."""
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    limit = 1024 * 1024

    await client.put(
        f"/exercises/{_ID}/media",
        files=[("files", ("big.png", b"x" * (limit * 2), "image/png"))],
    )

    assert len(service.calls[0][1][1][0]) == limit + 1


@pytest.mark.parametrize(
    ("error", "status_code"),
    [
        (ConflictError("only a candidate can change its media"), 409),
        (ValidationError("bad"), 422),
    ],
)
async def test_put_media_maps_service_errors(
    client: AsyncClient, service: _Service, error: Exception, status_code: int
) -> None:
    """Domain errors keep their HTTP status."""
    service.error = error

    response = await client.put(
        f"/exercises/{_ID}/media", files=[("files", ("a.png", b"x", "image/png"))]
    )

    assert response.status_code == status_code
    assert response.json() == {"detail": str(error)}


async def test_delete_media_returns_the_exercise_without_pictures(
    client: AsyncClient, service: _Service
) -> None:
    """DELETE clears the media and answers with an empty link list."""
    response = await client.delete(f"/exercises/{_ID}/media")

    assert response.status_code == 200
    assert service.calls == [("clear", _ID)]
    assert response.json()["media_urls"] == []


async def test_delete_media_maps_a_conflict(
    client: AsyncClient, service: _Service
) -> None:
    """An approved exercise answers 409 with the service message."""
    service.error = ConflictError("only a candidate can change its media")

    response = await client.delete(f"/exercises/{_ID}/media")

    assert response.status_code == 409
    assert response.json() == {"detail": "only a candidate can change its media"}


async def test_put_media_refuses_too_many_files_before_reading_any(
    client: AsyncClient, service: _Service
) -> None:
    """The count is checked first, so a flood of parts is never loaded."""
    response = await client.put(
        f"/exercises/{_ID}/media",
        files=[("files", (f"{i}.png", b"x", "image/png")) for i in range(6)],
    )

    assert response.status_code == 422
    assert service.calls == []


async def test_put_answer_media_passes_the_files_and_returns_separate_links(
    client: AsyncClient, service: _Service
) -> None:
    """The answer pictures are a list of their own, next to the condition's."""
    response = await client.put(
        f"/exercises/{_ID}/answer-media",
        files=[
            ("files", ("a.png", b"first", "image/png")),
            ("files", ("b.png", b"second", "image/png")),
        ],
    )

    assert response.status_code == 200
    assert service.calls == [("replace-answer", (_ID, [b"first", b"second"]))]
    assert response.json()["media_urls"] == ["link://c/0"]
    assert response.json()["answer_media_urls"] == ["link://a/0", "link://a/1"]


async def test_put_answer_media_refuses_too_many_files_before_reading(
    client: AsyncClient, service: _Service
) -> None:
    """The count is checked first, as for the condition pictures."""
    response = await client.put(
        f"/exercises/{_ID}/answer-media",
        files=[("files", (f"{i}.png", b"x", "image/png")) for i in range(6)],
    )

    assert response.status_code == 422
    assert service.calls == []


async def test_delete_answer_media_clears_only_the_answer_pictures(
    client: AsyncClient, service: _Service
) -> None:
    """DELETE answers with the exercise and an empty answer list."""
    response = await client.delete(f"/exercises/{_ID}/answer-media")

    assert response.status_code == 200
    assert service.calls == [("clear-answer", _ID)]
    assert response.json()["answer_media_urls"] == []
    assert response.json()["media_urls"] == ["link://c/0"]


async def test_answer_media_routes_map_a_conflict(
    client: AsyncClient, service: _Service
) -> None:
    """An approved exercise answers 409 on both verbs."""
    service.error = ConflictError("fixed")

    put = await client.put(
        f"/exercises/{_ID}/answer-media",
        files=[("files", ("a.png", b"x", "image/png"))],
    )
    delete = await client.delete(f"/exercises/{_ID}/answer-media")

    assert (put.status_code, delete.status_code) == (409, 409)


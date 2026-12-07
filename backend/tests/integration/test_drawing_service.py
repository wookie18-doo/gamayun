import io

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette import status

from app.db.sql.models.enums import ExerciseStatus, Grade, Language
from app.services.content.drawing_service import DrawingService
from app.services.errors import PermissionDenied, ValidationError
from tests.fakes import FakeStorage
from tests.integration.api_helpers import API, bearer
from tests.integration.family_factories import actor_for, make_family


def _png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), "white").save(buffer, format="PNG")
    return buffer.getvalue()


async def test_upload_creates_an_approved_drawing(dbsession: AsyncSession) -> None:
    """A parent's picture becomes an approved exercise with a JPEG media row."""
    fam = await make_family(dbsession)
    storage = FakeStorage()
    dto = await DrawingService(dbsession, storage).upload(
        actor_for(fam.parent),
        _png(),
        title="Кот",
        level=2,
        grade=Grade.G1,
        language=Language.RU,
    )
    assert dto.subject_code == "drawing"
    assert dto.task_type_code == "copy_picture"
    assert dto.status == ExerciseStatus.APPROVED
    assert dto.family_id == fam.family.id
    assert dto.body == {"title": "Кот", "instruction": ""}
    assert dto.answer is None
    [key] = dto.media
    assert key == f"exercises/{fam.family.id}/{dto.id}/0.jpg"
    assert (await storage.get(key))[:2] == b"\xff\xd8"


async def test_upload_validates_input_and_role(dbsession: AsyncSession) -> None:
    """Children cannot upload; bad images, titles and levels are refused."""
    fam = await make_family(dbsession)
    service = DrawingService(dbsession, FakeStorage())
    args = {"title": "Кот", "level": 2, "grade": Grade.G1, "language": Language.RU}
    with pytest.raises(PermissionDenied):
        await service.upload(actor_for(fam.child), _png(), **args)
    with pytest.raises(ValidationError, match="readable"):
        await service.upload(actor_for(fam.parent), b"nope", **args)
    with pytest.raises(ValidationError, match="level"):
        await service.upload(actor_for(fam.parent), _png(), **{**args, "level": 11})
    with pytest.raises(ValidationError, match="title"):
        await service.upload(actor_for(fam.parent), _png(), **{**args, "title": " "})


async def test_upload_over_http(
    client: AsyncClient, dbsession: AsyncSession, content_env: FakeStorage
) -> None:
    """The multipart endpoint answers 201; anonymous callers get 401."""
    fam = await make_family(dbsession)
    form = {"title": "Дом", "grade": "g1", "language": "ru", "level": "4"}
    files = {"file": ("house.png", _png(), "image/png")}
    anonymous = await client.post(f"{API}/drawings", data=form, files=files)
    assert anonymous.status_code == status.HTTP_401_UNAUTHORIZED
    created = await client.post(
        f"{API}/drawings", data=form, files=files, headers=bearer(fam.parent)
    )
    assert created.status_code == status.HTTP_201_CREATED
    body = created.json()
    assert body["subject_code"] == "drawing"
    assert body["level"] == 4
    assert len(body["media_urls"]) == 1
    assert len(content_env.objects) == 1
    forbidden = await client.post(
        f"{API}/drawings", data=form, files=files, headers=bearer(fam.child)
    )
    assert forbidden.status_code == status.HTTP_403_FORBIDDEN

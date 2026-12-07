from httpx import AsyncClient
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette import status

from app.api.dependencies.content import get_translation_service
from app.config.settings import settings
from app.db.sql.models.enums import ExerciseStatus
from app.services.content.translation_service import TranslationService
from tests.fakes import FakeStorage, FakeTranslator
from tests.integration.api_helpers import API, bearer
from tests.integration.content_factories import make_exercise
from tests.integration.family_factories import make_family


async def test_translation_endpoints_without_a_deepl_key(
    client: AsyncClient, dbsession: AsyncSession, content_env: FakeStorage
) -> None:
    """Without a DeepL key the endpoint answers 503, not 500."""
    fam = await make_family(dbsession)
    exercise = await make_exercise(dbsession, fam.family.id, status=ExerciseStatus.APPROVED)
    response = await client.post(
        f"{API}/exercises/{exercise.id}/translations",
        json={"language": "sl"},
        headers=bearer(fam.parent),
    )
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE


async def test_translate_and_list_over_http(
    client: AsyncClient, dbsession: AsyncSession, content_env: FakeStorage, fastapi_app
) -> None:  # noqa: ANN001
    """A parent translates an exercise and lists its translations."""
    from app.services.subjects.math import MathModule
    from app.services.subjects.registry import SubjectRegistry

    registry = SubjectRegistry()
    registry.register(MathModule())
    fastapi_app.dependency_overrides[get_translation_service] = lambda: TranslationService(
        dbsession, FakeTranslator(), content_env, registry, settings
    )
    try:
        fam = await make_family(dbsession)
        exercise = await make_exercise(
            dbsession,
            fam.family.id,
            status=ExerciseStatus.APPROVED,
            body={"question": "Сколько будет 2 + 3?"},
        )
        headers = bearer(fam.parent)
        created = await client.post(
            f"{API}/exercises/{exercise.id}/translations", json={"language": "sl"}, headers=headers
        )
        assert created.status_code == status.HTTP_201_CREATED
        body = created.json()
        assert body["language"] == "sl"
        assert body["status"] == "candidate"
        assert body["origin"] == "translated"
        listed = await client.get(
            f"{API}/exercises/{exercise.id}/translations", headers=headers
        )
        assert [item["id"] for item in listed.json()] == [body["id"]]
        child = await client.get(
            f"{API}/exercises/{exercise.id}/translations", headers=bearer(fam.child)
        )
        assert child.status_code == status.HTTP_403_FORBIDDEN
    finally:
        fastapi_app.dependency_overrides.pop(get_translation_service, None)

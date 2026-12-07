from httpx import AsyncClient
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette import status

from tests.fakes import FakeStorage
from tests.integration.api_helpers import API, bearer
from tests.integration.family_factories import make_family


async def test_subjects_list_has_task_types_and_topics(
    client: AsyncClient, dbsession: AsyncSession, content_env: FakeStorage
) -> None:
    """Any member reads subjects with task types and a topic tree."""
    fam = await make_family(dbsession)

    response = await client.get(f"{API}/subjects", headers=bearer(fam.parent))

    assert response.status_code == status.HTTP_200_OK
    subjects = {s["code"]: s for s in response.json()}
    assert {"math", "spelling", "copybook", "drawing", "retelling"} <= set(subjects)
    math = subjects["math"]
    types = {t["code"]: t for t in math["task_types"]}
    assert {"numeric", "expression", "geometry"} <= set(types)
    assert types["numeric"]["check_mode"] == "auto"
    assert types["numeric"]["submission_kind"] == "photo"
    topics = {t["code"]: t for t in math["topics"]}
    assert topics["addition_subtraction"]["parent_code"] == "arithmetic"
    assert topics["arithmetic"]["parent_code"] is None


async def test_subjects_require_a_token(
    client: AsyncClient, content_env: FakeStorage
) -> None:
    """Anonymous callers, children included, are rejected."""
    response = await client.get(f"{API}/subjects")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED

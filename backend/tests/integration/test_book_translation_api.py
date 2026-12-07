from httpx import AsyncClient
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette import status

from tests.fakes import FakeJobDispatcher, FakeStorage
from tests.integration.api_helpers import API, bearer
from tests.integration.content_factories import make_book
from tests.integration.family_factories import make_family


async def test_translation_request_is_queued_after_commit(
    client: AsyncClient,
    dbsession: AsyncSession,
    content_env: FakeStorage,
    job_dispatcher: FakeJobDispatcher,
) -> None:
    """A parent's request answers 202 and queues the book translation job."""
    fam = await make_family(dbsession)
    book = await make_book(dbsession, fam.family.id)
    response = await client.post(
        f"{API}/books/{book.id}/translations",
        json={"language": "sl"},
        headers=bearer(fam.parent),
    )
    assert response.status_code == status.HTTP_202_ACCEPTED
    assert job_dispatcher.calls == [
        ("content.translate_book", (str(book.id), "sl", str(fam.family.id)), {})
    ]


async def test_translation_request_validation_and_access(
    client: AsyncClient,
    dbsession: AsyncSession,
    content_env: FakeStorage,
    job_dispatcher: FakeJobDispatcher,
) -> None:
    """Same language is 422, a stranger's book 404, a child 403, nothing is queued."""
    fam = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await make_book(dbsession, fam.family.id)
    url = f"{API}/books/{book.id}/translations"
    same = await client.post(url, json={"language": "ru"}, headers=bearer(fam.parent))
    assert same.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    stranger = await client.post(url, json={"language": "sl"}, headers=bearer(other.parent))
    assert stranger.status_code == status.HTTP_404_NOT_FOUND
    child = await client.post(url, json={"language": "sl"}, headers=bearer(fam.child))
    assert child.status_code == status.HTTP_403_FORBIDDEN
    assert job_dispatcher.calls == []

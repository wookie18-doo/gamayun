import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette import status

from app.config.settings import settings
from app.db.sql.models.enums import BookVisibility, Grade, Language, Track
from tests.fakes import FakeJobDispatcher, FakeStorage
from tests.integration.api_helpers import API, bearer
from tests.integration.content_factories import (
    PDF_BYTES,
    make_book,
    make_exercise,
    make_page,
)
from tests.integration.family_factories import make_family

_FORM = {
    "title": "Math 1",
    "subject": "math",
    "grade": "g1",
    "track": "regular",
    "language": "ru",
    "author": "Author",
}


def _file(data: bytes = PDF_BYTES) -> dict[str, Any]:
    return {"file": ("book.pdf", data, "application/pdf")}


async def test_parent_uploads_book_and_import_is_queued_after_request(
    client: AsyncClient,
    dbsession: AsyncSession,
    content_env: FakeStorage,
    job_dispatcher: FakeJobDispatcher,
) -> None:
    """A parent's upload answers 201 and the import job is recorded."""
    fam = await make_family(dbsession)

    response = await client.post(
        f"{API}/books", data=_FORM, files=_file(), headers=bearer(fam.parent)
    )

    body = response.json()
    assert response.status_code == status.HTTP_201_CREATED
    assert body["title"] == "Math 1"
    assert body["status"] == "uploaded"
    assert body["subject_code"] == "math"
    assert body["family_id"] == str(fam.family.id)
    assert list(content_env.objects.values()) == [PDF_BYTES]
    assert job_dispatcher.calls == [("content.import_book", (body["id"],), {})]


async def test_bad_upload_dispatches_nothing(
    client: AsyncClient,
    dbsession: AsyncSession,
    content_env: FakeStorage,
    job_dispatcher: FakeJobDispatcher,
) -> None:
    """A rejected upload queues no job and stores no file."""
    fam = await make_family(dbsession)

    not_a_book = await client.post(
        f"{API}/books",
        data=_FORM,
        files=_file(b"plain text"),
        headers=bearer(fam.parent),
    )
    bad_subject = await client.post(
        f"{API}/books",
        data={**_FORM, "subject": "nope"},
        files=_file(),
        headers=bearer(fam.parent),
    )

    assert not_a_book.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert bad_subject.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert job_dispatcher.calls == []
    assert content_env.objects == {}


async def test_upload_over_limit_is_refused_before_the_service(
    client: AsyncClient,
    dbsession: AsyncSession,
    content_env: FakeStorage,
    job_dispatcher: FakeJobDispatcher,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A file above MAX_UPLOAD_MB gets 413 and nothing is stored."""
    monkeypatch.setattr(settings, "max_upload_mb", 0)
    fam = await make_family(dbsession)

    response = await client.post(
        f"{API}/books", data=_FORM, files=_file(), headers=bearer(fam.parent)
    )

    assert response.status_code == status.HTTP_413_CONTENT_TOO_LARGE
    assert job_dispatcher.calls == []
    assert content_env.objects == {}


async def test_content_length_over_limit_is_refused_early(
    client: AsyncClient,
    dbsession: AsyncSession,
    content_env: FakeStorage,
    job_dispatcher: FakeJobDispatcher,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A body above limit plus 1 MiB slack is refused by its header alone."""
    monkeypatch.setattr(settings, "max_upload_mb", 0)
    fam = await make_family(dbsession)
    big = PDF_BYTES + b"0" * (2 * 1024 * 1024)

    response = await client.post(
        f"{API}/books", data=_FORM, files=_file(big), headers=bearer(fam.parent)
    )

    assert response.status_code == status.HTTP_413_CONTENT_TOO_LARGE
    assert response.json()["detail"] == "request body is too large"
    assert job_dispatcher.calls == []
    assert content_env.objects == {}


async def test_patch_with_visibility_only_changes_nothing_else(
    client: AsyncClient, dbsession: AsyncSession, content_env: FakeStorage
) -> None:
    """A visibility-only PATCH keeps the metadata untouched."""
    fam = await make_family(dbsession)
    book = await make_book(dbsession, fam.family.id, title="Keep")

    headers = bearer(fam.parent)

    response = await client.patch(
        f"{API}/books/{book.id}", json={"visibility": "public"}, headers=headers
    )
    empty = await client.patch(f"{API}/books/{book.id}", json={}, headers=headers)

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["visibility"] == "public"
    assert response.json()["title"] == "Keep"
    assert empty.json()["title"] == "Keep"


async def test_anonymous_cannot_use_books(
    client: AsyncClient, content_env: FakeStorage
) -> None:
    """Without a token (children have none) every book route answers 401."""
    upload = await client.post(f"{API}/books", data=_FORM, files=_file())
    listing = await client.get(f"{API}/books")
    one = await client.get(f"{API}/books/{uuid.uuid4()}")

    assert upload.status_code == status.HTTP_401_UNAUTHORIZED
    assert listing.status_code == status.HTTP_401_UNAUTHORIZED
    assert one.status_code == status.HTTP_401_UNAUTHORIZED


async def test_list_filters_and_scope(
    client: AsyncClient, dbsession: AsyncSession, content_env: FakeStorage
) -> None:
    """Listing filters by grade, track, language and scope."""
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    own = await make_book(dbsession, mine.family.id, title="Own")
    olympiad = await make_book(
        dbsession,
        mine.family.id,
        title="Olympiad",
        grade=Grade.G2,
        track=Track.OLYMPIAD,
        language=Language.SL,
    )
    shared = await make_book(
        dbsession,
        other.family.id,
        title="Shared",
        visibility=BookVisibility.PUBLIC,
    )
    await make_book(dbsession, other.family.id, title="Hidden")
    headers = bearer(mine.parent)

    async def ids(query: str) -> set[str]:
        response = await client.get(f"{API}/books{query}", headers=headers)
        assert response.status_code == status.HTTP_200_OK
        return {item["id"] for item in response.json()}

    assert await ids("") == {str(own.id), str(olympiad.id), str(shared.id)}
    assert await ids("?scope=family") == {str(own.id), str(olympiad.id)}
    assert await ids("?scope=public") == {str(shared.id)}
    assert await ids("?grade=g2") == {str(olympiad.id)}
    assert await ids("?track=olympiad") == {str(olympiad.id)}
    assert await ids("?language=sl") == {str(olympiad.id)}
    assert len(await ids("?limit=1")) == 1


async def test_foreign_private_book_is_404(
    client: AsyncClient, dbsession: AsyncSession, content_env: FakeStorage
) -> None:
    """Another family's private book cannot be read, changed or deleted."""
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await make_book(dbsession, other.family.id)
    await make_page(dbsession, book.id)
    headers = bearer(mine.parent)

    got = await client.get(f"{API}/books/{book.id}", headers=headers)
    page = await client.get(f"{API}/books/{book.id}/pages/1", headers=headers)
    patched = await client.patch(
        f"{API}/books/{book.id}", json={"title": "x"}, headers=headers
    )
    deleted = await client.delete(f"{API}/books/{book.id}", headers=headers)

    for response in (got, page, patched, deleted):
        assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_owner_publishes_book_and_other_family_reads_but_cannot_change(
    client: AsyncClient, dbsession: AsyncSession, content_env: FakeStorage
) -> None:
    """PATCH visibility=public shares a book read-only with other families."""
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await make_book(dbsession, mine.family.id)

    patched = await client.patch(
        f"{API}/books/{book.id}",
        json={"visibility": "public", "title": " New title ", "grade": "g3"},
        headers=bearer(mine.parent),
    )
    seen = await client.get(f"{API}/books/{book.id}", headers=bearer(other.parent))
    foreign_patch = await client.patch(
        f"{API}/books/{book.id}", json={"title": "x"}, headers=bearer(other.parent)
    )
    foreign_delete = await client.delete(
        f"{API}/books/{book.id}", headers=bearer(other.parent)
    )

    assert patched.status_code == status.HTTP_200_OK
    assert patched.json()["visibility"] == "public"
    assert patched.json()["title"] == "New title"
    assert patched.json()["grade"] == "g3"
    assert seen.status_code == status.HTTP_200_OK
    assert foreign_patch.status_code == status.HTTP_403_FORBIDDEN
    assert foreign_delete.status_code == status.HTTP_403_FORBIDDEN


async def test_page_has_signed_image_link_and_exercises(
    client: AsyncClient, dbsession: AsyncSession, content_env: FakeStorage
) -> None:
    """A page answers with an image link and its exercises, not storage keys."""
    fam = await make_family(dbsession)
    book = await make_book(dbsession, fam.family.id)
    page = await make_page(dbsession, book.id, 1, image_key="pages/p1.png")
    exercise = await make_exercise(
        dbsession, fam.family.id, book_id=book.id, book_page_id=page.id
    )

    response = await client.get(
        f"{API}/books/{book.id}/pages/1", headers=bearer(fam.parent)
    )
    missing = await client.get(
        f"{API}/books/{book.id}/pages/9", headers=bearer(fam.parent)
    )
    bad_number = await client.get(
        f"{API}/books/{book.id}/pages/0", headers=bearer(fam.parent)
    )

    body = response.json()
    assert response.status_code == status.HTTP_200_OK
    assert body["image_url"].startswith("fake://pages/p1.png")
    assert "image_key" not in body
    assert [e["id"] for e in body["exercises"]] == [str(exercise.id)]
    assert missing.status_code == status.HTTP_404_NOT_FOUND
    assert bad_number.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


async def test_delete_book_removes_it(
    client: AsyncClient, dbsession: AsyncSession, content_env: FakeStorage
) -> None:
    """DELETE answers 204 and the book is gone afterwards."""
    fam = await make_family(dbsession)
    book = await make_book(dbsession, fam.family.id)

    deleted = await client.delete(f"{API}/books/{book.id}", headers=bearer(fam.parent))
    after = await client.get(f"{API}/books/{book.id}", headers=bearer(fam.parent))

    assert deleted.status_code == status.HTTP_204_NO_CONTENT
    assert after.status_code == status.HTTP_404_NOT_FOUND

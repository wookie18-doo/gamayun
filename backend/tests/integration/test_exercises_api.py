import uuid

from httpx import AsyncClient
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette import status

from app.dal.exercise_query import ExerciseQuery
from app.db.sql.models.enums import (
    BookVisibility,
    ExerciseStatus,
    Grade,
    Language,
    Track,
)
from tests.fakes import FakeStorage
from tests.integration.api_helpers import API, bearer
from tests.integration.content_factories import (
    make_book,
    make_exercise,
    task_type_id_of,
)
from tests.integration.family_factories import make_family


async def test_anonymous_cannot_use_exercises(
    client: AsyncClient, content_env: FakeStorage
) -> None:
    """Without a token every exercise route answers 401."""
    listing = await client.get(f"{API}/exercises")
    bulk = await client.post(f"{API}/exercises/bulk-approve", json={"ids": []})

    assert listing.status_code == status.HTTP_401_UNAUTHORIZED
    assert bulk.status_code == status.HTTP_401_UNAUTHORIZED


async def test_list_filters_paging_and_media_links(
    client: AsyncClient, dbsession: AsyncSession, content_env: FakeStorage
) -> None:
    """Query filters narrow the list; media keys become links."""
    fam = await make_family(dbsession)
    book1 = await make_book(dbsession, fam.family.id)
    book2 = await make_book(dbsession, fam.family.id)
    e1 = await make_exercise(
        dbsession, fam.family.id, book_id=book1.id, body={"question": "Apples"}
    )
    e2 = await make_exercise(
        dbsession,
        fam.family.id,
        book_id=book1.id,
        task_type_id=await task_type_id_of(dbsession, "expression"),
        grade=Grade.G2,
        status=ExerciseStatus.APPROVED,
        body={"expression": "3+4"},
    )
    e3 = await make_exercise(
        dbsession,
        fam.family.id,
        book_id=book2.id,
        grade=Grade.G2,
        language=Language.SL,
        track=Track.OLYMPIAD,
        status=ExerciseStatus.APPROVED,
        body={"question": "Pears"},
    )
    await ExerciseQuery(dbsession).media.create(
        exercise_id=e1.id, storage_key="figures/f1.png", mime="image/png"
    )
    headers = bearer(fam.parent)

    async def ids(query: str) -> set[str]:
        response = await client.get(f"{API}/exercises{query}", headers=headers)
        assert response.status_code == status.HTTP_200_OK
        return {item["id"] for item in response.json()}

    everything = {str(e1.id), str(e2.id), str(e3.id)}
    assert await ids("") == everything
    assert await ids(f"?book={book1.id}") == {str(e1.id), str(e2.id)}
    assert await ids("?status=approved") == {str(e2.id), str(e3.id)}
    assert await ids("?subject=math") == everything
    assert await ids("?subject=spelling") == set()
    assert await ids("?task_type=expression") == {str(e2.id)}
    assert await ids("?grade=g2") == {str(e2.id), str(e3.id)}
    assert await ids("?track=olympiad") == {str(e3.id)}
    assert await ids("?language=sl") == {str(e3.id)}
    assert await ids("?q=apple") == {str(e1.id)}
    assert len(await ids("?limit=2")) == 2
    assert len(await ids("?limit=2&offset=2")) == 1

    one = await client.get(f"{API}/exercises?q=apple", headers=headers)
    [item] = one.json()
    assert item["media_urls"] == ["fake://figures/f1.png?expires=3600"]
    assert "media" not in item
    bad = await client.get(f"{API}/exercises?limit=0", headers=headers)
    assert bad.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


async def test_patch_edits_own_exercise(
    client: AsyncClient, dbsession: AsyncSession, content_env: FakeStorage
) -> None:
    """PATCH applies only the sent fields and validates them."""
    fam = await make_family(dbsession)
    book = await make_book(dbsession, fam.family.id)
    exercise = await make_exercise(dbsession, fam.family.id, book_id=book.id)
    headers = bearer(fam.parent)

    response = await client.patch(
        f"{API}/exercises/{exercise.id}",
        json={"answer": {"value": "12"}, "level": 5, "topic_code": "logic"},
        headers=headers,
    )
    bad_level = await client.patch(
        f"{API}/exercises/{exercise.id}", json={"level": 99}, headers=headers
    )
    bad_body = await client.patch(
        f"{API}/exercises/{exercise.id}",
        json={"body": {"unknown": 1}},
        headers=headers,
    )

    body = response.json()
    assert response.status_code == status.HTTP_200_OK
    assert body["id"] == str(exercise.id)
    assert body["answer"] == {"value": "12"}
    assert (body["level"], body["topic_code"]) == (5, "logic")
    assert body["body"] == {"question": "Q"}
    assert bad_level.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert bad_body.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


async def test_patch_of_foreign_exercises(
    client: AsyncClient, dbsession: AsyncSession, content_env: FakeStorage
) -> None:
    """A private foreign exercise is 404; a public one is edited as a copy."""
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    private_book = await make_book(dbsession, other.family.id)
    private = await make_exercise(dbsession, other.family.id, book_id=private_book.id)
    public_book = await make_book(
        dbsession, other.family.id, visibility=BookVisibility.PUBLIC
    )
    public = await make_exercise(
        dbsession,
        other.family.id,
        book_id=public_book.id,
        status=ExerciseStatus.APPROVED,
    )
    headers = bearer(mine.parent)

    hidden = await client.patch(
        f"{API}/exercises/{private.id}", json={"level": 3}, headers=headers
    )
    copied = await client.patch(
        f"{API}/exercises/{public.id}", json={"level": 3}, headers=headers
    )

    assert hidden.status_code == status.HTTP_404_NOT_FOUND
    assert copied.status_code == status.HTTP_200_OK
    assert copied.json()["id"] != str(public.id)
    assert copied.json()["family_id"] == str(mine.family.id)
    assert copied.json()["origin"] == "edited"
    assert public.level != 3


async def test_bulk_approve_is_scoped_to_the_family(
    client: AsyncClient, dbsession: AsyncSession, content_env: FakeStorage
) -> None:
    """Own candidates are approved; a foreign id fails the whole call."""
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    book = await make_book(dbsession, mine.family.id)
    first = await make_exercise(dbsession, mine.family.id, book_id=book.id)
    second = await make_exercise(dbsession, mine.family.id, book_id=book.id)
    foreign = await make_exercise(dbsession, other.family.id)
    headers = bearer(mine.parent)

    mixed = await client.post(
        f"{API}/exercises/bulk-approve",
        json={"ids": [str(first.id), str(foreign.id)]},
        headers=headers,
    )
    unknown = await client.post(
        f"{API}/exercises/bulk-approve",
        json={"ids": [str(uuid.uuid4())]},
        headers=headers,
    )
    empty = await client.post(
        f"{API}/exercises/bulk-approve", json={"ids": []}, headers=headers
    )
    ok = await client.post(
        f"{API}/exercises/bulk-approve",
        json={"ids": [str(first.id), str(second.id)]},
        headers=headers,
    )

    assert mixed.status_code == status.HTTP_404_NOT_FOUND
    assert unknown.status_code == status.HTTP_404_NOT_FOUND
    assert empty.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert ok.status_code == status.HTTP_200_OK
    assert {e["status"] for e in ok.json()} == {"approved"}
    assert foreign.status == ExerciseStatus.CANDIDATE


async def test_delete_candidate_but_not_approved_or_foreign(
    client: AsyncClient, dbsession: AsyncSession, content_env: FakeStorage
) -> None:
    """A candidate is deleted; an approved or foreign exercise is not."""
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    candidate = await make_exercise(dbsession, mine.family.id)
    approved = await make_exercise(
        dbsession, mine.family.id, status=ExerciseStatus.APPROVED
    )
    foreign = await make_exercise(dbsession, other.family.id)
    headers = bearer(mine.parent)

    gone = await client.delete(f"{API}/exercises/{candidate.id}", headers=headers)
    again = await client.delete(f"{API}/exercises/{candidate.id}", headers=headers)
    kept = await client.delete(f"{API}/exercises/{approved.id}", headers=headers)
    hidden = await client.delete(f"{API}/exercises/{foreign.id}", headers=headers)

    assert gone.status_code == status.HTTP_204_NO_CONTENT
    assert again.status_code == status.HTTP_404_NOT_FOUND
    assert kept.status_code == status.HTTP_409_CONFLICT
    assert hidden.status_code == status.HTTP_404_NOT_FOUND


async def test_reject_marks_candidates_rejected(
    client: AsyncClient, dbsession: AsyncSession, content_env: FakeStorage
) -> None:
    """POST /exercises/reject keeps the rows as rejected; repeats are no-ops."""
    fam = await make_family(dbsession)
    first = await make_exercise(dbsession, fam.family.id)
    second = await make_exercise(
        dbsession, fam.family.id, status=ExerciseStatus.REJECTED
    )
    ids = [str(first.id), str(second.id)]

    response = await client.post(
        f"{API}/exercises/reject", json={"ids": ids}, headers=bearer(fam.parent)
    )

    assert response.status_code == status.HTTP_200_OK
    assert {row["id"] for row in response.json()} == set(ids)
    assert {row["status"] for row in response.json()} == {"rejected"}
    listing = await client.get(
        f"{API}/exercises", params={"status": "rejected"}, headers=bearer(fam.parent)
    )
    assert {row["id"] for row in listing.json()} == set(ids)


async def test_reject_conflicts_and_scope(
    client: AsyncClient, dbsession: AsyncSession, content_env: FakeStorage
) -> None:
    """Approved is 409, foreign or unknown is 404, empty is 422, child is 403."""
    fam = await make_family(dbsession)
    other = await make_family(dbsession)
    approved = await make_exercise(
        dbsession, fam.family.id, status=ExerciseStatus.APPROVED
    )
    candidate = await make_exercise(dbsession, fam.family.id)
    foreign = await make_exercise(dbsession, other.family.id)
    url = f"{API}/exercises/reject"
    headers = bearer(fam.parent)

    conflict = await client.post(
        url, json={"ids": [str(candidate.id), str(approved.id)]}, headers=headers
    )
    missing = await client.post(
        url, json={"ids": [str(foreign.id)]}, headers=headers
    )
    empty = await client.post(url, json={"ids": []}, headers=headers)
    forbidden = await client.post(
        url, json={"ids": [str(candidate.id)]}, headers=bearer(fam.child)
    )
    anonymous = await client.post(url, json={"ids": [str(candidate.id)]})

    assert conflict.status_code == status.HTTP_409_CONFLICT
    assert candidate.status == ExerciseStatus.CANDIDATE
    assert missing.status_code == status.HTTP_404_NOT_FOUND
    assert empty.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert forbidden.status_code == status.HTTP_403_FORBIDDEN
    assert anonymous.status_code == status.HTTP_401_UNAUTHORIZED

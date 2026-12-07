import base64
import re
import uuid

from httpx import AsyncClient
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette import status

from app.db.sql.models.enums import Grade, Language
from app.db.sql.models.role_based import Role
from app.services.permissions import Role as RoleCode
from tests.fakes import FakeRedisService
from tests.integration.api_helpers import API, bearer
from tests.integration.conftest import BOT_USERNAME
from tests.integration.family_factories import (
    make_child_profile,
    make_family,
    make_invite,
    make_user,
)

_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_CODE_RE = re.compile(r"^[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$")
_LINK_TTL = 15 * 60
_MEMBERS = 3


async def test_me_returns_own_account(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """GET /me answers with the caller's own account and role code."""
    fam = await make_family(dbsession)
    response = await client.get(f"{API}/me", headers=bearer(fam.parent))
    body = response.json()
    assert response.status_code == status.HTTP_200_OK
    assert body["id"] == str(fam.parent.id)
    assert body["family_id"] == str(fam.family.id)
    assert body["role"] == "parent"
    assert "hashed_password" not in body


async def test_patch_me_changes_only_given_fields(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """PATCH /me applies the sent fields and trims names."""
    fam = await make_family(dbsession)
    response = await client.patch(
        f"{API}/me",
        json={
            "first_name": " Nina ",
            "timezone": "Europe/Ljubljana",
            "notify_weekly": False,
            "phone": "+386123",
        },
        headers=bearer(fam.owner),
    )
    body = response.json()
    assert response.status_code == status.HTTP_200_OK
    assert body["first_name"] == "Nina"
    assert body["last_name"] == fam.owner.last_name
    assert body["timezone"] == "Europe/Ljubljana"
    assert body["notify_weekly"] is False
    assert body["notify_submissions"] is True
    assert body["phone"] == "+386123"

    cleared = await client.patch(
        f"{API}/me", json={"phone": None}, headers=bearer(fam.owner)
    )
    assert cleared.json()["phone"] is None


async def test_patch_me_validates_values(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """Unknown timezone, null name and a taken username are rejected."""
    fam = await make_family(dbsession)
    headers = bearer(fam.owner)
    bad_zone = await client.patch(
        f"{API}/me", json={"timezone": "Mars/Base"}, headers=headers
    )
    null_name = await client.patch(
        f"{API}/me", json={"first_name": None}, headers=headers
    )
    taken = await client.patch(
        f"{API}/me", json={"username": fam.parent.username}, headers=headers
    )
    assert bad_zone.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert null_name.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert taken.status_code == status.HTTP_409_CONFLICT


async def test_telegram_link_stores_one_time_token(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """POST /me/telegram-link returns a deep link backed by a 15 minute token."""
    fam = await make_family(dbsession)
    response = await client.post(f"{API}/me/telegram-link", headers=bearer(fam.owner))
    body = response.json()
    assert response.status_code == status.HTTP_200_OK
    prefix = f"https://t.me/{BOT_USERNAME}?start=link_"
    assert body["deep_link"].startswith(prefix)
    token = body["deep_link"].removeprefix(prefix)
    assert api_env.values == {f"tglink:{token}": str(fam.owner.id)}
    assert api_env.ttls[f"tglink:{token}"] == _LINK_TTL
    assert body["expires_in_seconds"] == _LINK_TTL


async def test_family_read_and_update_by_role(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """Any member reads the family; only the owner changes it, partially."""
    fam = await make_family(dbsession)
    read = await client.get(f"{API}/family", headers=bearer(fam.parent))
    assert read.json() == {
        "id": str(fam.family.id),
        "name": "Test",
        "timezone": "UTC",
    }
    forbidden = await client.patch(
        f"{API}/family", json={"name": "X"}, headers=bearer(fam.parent)
    )
    assert forbidden.status_code == status.HTTP_403_FORBIDDEN

    renamed = await client.patch(
        f"{API}/family", json={"name": " Lees "}, headers=bearer(fam.owner)
    )
    assert renamed.json()["name"] == "Lees"
    assert renamed.json()["timezone"] == "UTC"
    zoned = await client.patch(
        f"{API}/family",
        json={"timezone": "Europe/Ljubljana"},
        headers=bearer(fam.owner),
    )
    assert zoned.json() == {
        "id": str(fam.family.id),
        "name": "Lees",
        "timezone": "Europe/Ljubljana",
    }
    bad = await client.patch(
        f"{API}/family", json={"timezone": "Nope/Nope"}, headers=bearer(fam.owner)
    )
    assert bad.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


async def test_family_users_listing(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """Owner and parent list the members of their own family only."""
    fam = await make_family(dbsession)
    await make_family(dbsession)
    for user in (fam.owner, fam.parent):
        response = await client.get(f"{API}/family/users", headers=bearer(user))
        rows = response.json()
        assert response.status_code == status.HTTP_200_OK
        assert {row["id"]: row["role"] for row in rows} == {
            str(fam.owner.id): "owner",
            str(fam.parent.id): "parent",
            str(fam.child.id): "child",
        }
        assert len(rows) == _MEMBERS


async def test_family_user_update_and_delete(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """The owner deactivates and deletes members; a parent cannot."""
    fam = await make_family(dbsession)
    url = f"{API}/family/users/{fam.parent.id}"
    denied = await client.patch(
        url, json={"is_active": False}, headers=bearer(fam.parent)
    )
    child_url = f"{API}/family/users/{fam.child.id}"
    denied_delete = await client.delete(child_url, headers=bearer(fam.parent))
    assert denied.status_code == status.HTTP_403_FORBIDDEN
    assert denied_delete.status_code == status.HTTP_403_FORBIDDEN

    changed = await client.patch(
        url, json={"is_active": False}, headers=bearer(fam.owner)
    )
    assert changed.json()["is_active"] is False
    assert changed.json()["role"] == "parent"
    promoted = await client.patch(
        url, json={"role": "owner"}, headers=bearer(fam.owner)
    )
    assert promoted.json()["role"] == "owner"

    deleted = await client.delete(child_url, headers=bearer(fam.owner))
    assert deleted.status_code == status.HTTP_204_NO_CONTENT
    rows = (await client.get(f"{API}/family/users", headers=bearer(fam.owner))).json()
    assert {row["id"] for row in rows} == {str(fam.owner.id), str(fam.parent.id)}


async def test_last_owner_cannot_be_removed(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """Deleting or demoting the only active owner is a 409."""
    fam = await make_family(dbsession)
    url = f"{API}/family/users/{fam.owner.id}"
    deleted = await client.delete(url, headers=bearer(fam.owner))
    demoted = await client.patch(
        url, json={"role": "parent"}, headers=bearer(fam.owner)
    )
    assert deleted.status_code == status.HTTP_409_CONFLICT
    assert demoted.status_code == status.HTTP_409_CONFLICT


async def test_foreign_family_user_is_404(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """Members of another family look like they do not exist."""
    fam = await make_family(dbsession)
    other = await make_family(dbsession)
    url = f"{API}/family/users/{other.parent.id}"
    patched = await client.patch(
        url, json={"is_active": False}, headers=bearer(fam.owner)
    )
    deleted = await client.delete(url, headers=bearer(fam.owner))
    assert patched.status_code == status.HTTP_404_NOT_FOUND
    assert deleted.status_code == status.HTTP_404_NOT_FOUND
    assert other.parent.is_active is True


async def test_parent_creates_child(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """POST /children creates a child with a profile in the caller's family."""
    fam = await make_family(dbsession)
    response = await client.post(
        f"{API}/children",
        json={"first_name": "Tim", "last_name": "Lee", "grade": "g2"},
        headers=bearer(fam.parent),
    )
    body = response.json()
    assert response.status_code == status.HTTP_201_CREATED
    assert body["role"] == "child"
    assert body["family_id"] == str(fam.family.id)
    assert "password" not in body
    rows = (await client.get(f"{API}/family/users", headers=bearer(fam.owner))).json()
    assert body["id"] in {row["id"] for row in rows}


async def test_child_profile_update(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """PATCH /children/{id} changes settings and replaces reminders."""
    fam = await make_family(dbsession)
    created = await client.post(
        f"{API}/children",
        json={"first_name": "Tim", "last_name": "Lee", "grade": "g2"},
        headers=bearer(fam.parent),
    )
    url = f"{API}/children/{created.json()['id']}"
    response = await client.patch(
        url,
        json={
            "grade": "g3",
            "language": "sl",
            "weekly_total": 12,
            "send_weekday": 5,
            "send_time": "17:30:00",
            "reminders": [
                {"weekday": 3, "time": "09:30:00"},
                {"weekday": 1, "time": "16:00:00"},
                {"weekday": 1, "time": "16:00:00"},
            ],
        },
        headers=bearer(fam.parent),
    )
    body = response.json()
    assert response.status_code == status.HTTP_200_OK
    assert body["user_id"] == created.json()["id"]
    assert (body["grade"], body["language"], body["weekly_total"]) == ("g3", "sl", 12)
    assert (body["send_weekday"], body["send_time"]) == (5, "17:30:00")
    assert body["draft_weekday"] == 4
    assert body["reminders"] == [
        {"weekday": 1, "time": "16:00:00"},
        {"weekday": 3, "time": "09:30:00"},
    ]

    partial = await client.patch(
        url, json={"use_generated": False}, headers=bearer(fam.parent)
    )
    assert partial.json()["use_generated"] is False
    assert partial.json()["grade"] == "g3"
    assert len(partial.json()["reminders"]) == len(body["reminders"])

    cleared = await client.patch(url, json={"reminders": []}, headers=bearer(fam.owner))
    assert cleared.json()["reminders"] == []


async def test_child_profile_update_validates(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """Out-of-range weekdays, totals and nulls are 422."""
    fam = await make_family(dbsession)
    created = await client.post(
        f"{API}/children",
        json={"first_name": "Tim", "last_name": "Lee", "grade": "g2"},
        headers=bearer(fam.parent),
    )
    url = f"{API}/children/{created.json()['id']}"
    for body in (
        {"send_weekday": 7},
        {"weekly_total": 0},
        {"grade": None},
        {"reminders": None},
        {"reminders": [{"weekday": 9, "time": "10:00:00"}]},
        {"language": "xx"},
    ):
        response = await client.patch(url, json=body, headers=bearer(fam.parent))
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT, body


async def test_child_update_hides_foreign_and_non_child_ids(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """Another family's child and non-child members are 404."""
    fam = await make_family(dbsession)
    other = await make_family(dbsession)
    for target in (other.child.id, fam.parent.id, uuid.uuid4()):
        response = await client.patch(
            f"{API}/children/{target}",
            json={"weekly_total": 5},
            headers=bearer(fam.owner),
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_create_parent_invite_returns_code_link_and_qr(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """POST /invites shows the code, deep link and QR once."""
    fam = await make_family(dbsession)
    response = await client.post(
        f"{API}/invites", json={"role": "parent"}, headers=bearer(fam.owner)
    )
    body = response.json()
    assert response.status_code == status.HTTP_201_CREATED
    assert _CODE_RE.match(body["code"])
    code = body["code"].replace("-", "")
    assert body["deep_link"] == f"https://t.me/{BOT_USERNAME}?start=inv_{code}"
    assert base64.b64decode(body["qr_png_base64"]).startswith(_PNG_MAGIC)


async def test_invite_creation_rules_by_role(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """A parent invites children only; invalid combinations are rejected."""
    fam = await make_family(dbsession)
    parent_invite = await client.post(
        f"{API}/invites", json={"role": "parent"}, headers=bearer(fam.parent)
    )
    child_invite = await client.post(
        f"{API}/invites",
        json={"role": "child", "child_user_id": str(fam.child.id)},
        headers=bearer(fam.parent),
    )
    no_child = await client.post(
        f"{API}/invites", json={"role": "child"}, headers=bearer(fam.owner)
    )
    owner_role = await client.post(
        f"{API}/invites", json={"role": "owner"}, headers=bearer(fam.owner)
    )
    assert parent_invite.status_code == status.HTTP_403_FORBIDDEN
    assert child_invite.status_code == status.HTTP_201_CREATED
    assert no_child.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert owner_role.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


async def test_child_invite_for_foreign_child_is_404(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """A child of another family cannot be bound by this family's invite."""
    fam = await make_family(dbsession)
    other = await make_family(dbsession)
    response = await client.post(
        f"{API}/invites",
        json={"role": "child", "child_user_id": str(other.child.id)},
        headers=bearer(fam.owner),
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_invite_list_and_revoke(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """Listing never shows codes; DELETE revokes an own invite."""
    fam = await make_family(dbsession)
    created = await client.post(
        f"{API}/invites", json={"role": "parent"}, headers=bearer(fam.owner)
    )
    listed = await client.get(f"{API}/invites", headers=bearer(fam.parent))
    rows = listed.json()
    assert listed.status_code == status.HTTP_200_OK
    assert len(rows) == 1
    assert rows[0]["role"] == "parent"
    assert rows[0]["revoked_at"] is None
    assert not {"code", "code_hash", "deep_link"} & set(rows[0])
    assert created.json()["code"] not in listed.text

    url = f"{API}/invites/{rows[0]['id']}"
    denied = await client.delete(url, headers=bearer(fam.parent))
    revoked = await client.delete(url, headers=bearer(fam.owner))
    after = (await client.get(f"{API}/invites", headers=bearer(fam.owner))).json()
    assert denied.status_code == status.HTTP_403_FORBIDDEN
    assert revoked.status_code == status.HTTP_204_NO_CONTENT
    assert after[0]["revoked_at"] is not None


async def test_foreign_and_unknown_invites_are_404(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """Revoking another family's invite or a random id is a 404."""
    fam = await make_family(dbsession)
    other = await make_family(dbsession)
    role_id = (
        await dbsession.exec(select(Role.id).where(Role.name == RoleCode.PARENT))
    ).one()
    foreign = make_invite(other.family.id, role_id, other.owner.id)
    dbsession.add(foreign)
    await dbsession.flush()
    for invite_id in (foreign.id, uuid.uuid4()):
        response = await client.delete(
            f"{API}/invites/{invite_id}", headers=bearer(fam.owner)
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
    assert foreign.revoked_at is None


async def test_invite_qr_png_endpoint_does_not_exist(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """The QR is only available in the creation response, so the GET is a 404."""
    fam = await make_family(dbsession)
    await client.post(
        f"{API}/invites", json={"role": "parent"}, headers=bearer(fam.owner)
    )
    invite_id = (await client.get(f"{API}/invites", headers=bearer(fam.owner))).json()[
        0
    ]["id"]
    response = await client.get(
        f"{API}/invites/{invite_id}/qr.png", headers=bearer(fam.owner)
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_child_profile_read(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """GET /children/{id} returns what PATCH returns, for parent and child."""
    fam = await make_family(dbsession)
    dbsession.add(
        make_child_profile(fam.child.id, grade=Grade.G2, language=Language.SL)
    )
    await dbsession.flush()
    url = f"{API}/children/{fam.child.id}"
    patched = await client.patch(
        url,
        json={"reminders": [{"weekday": 2, "time": "10:00:00"}]},
        headers=bearer(fam.parent),
    )

    for user in (fam.parent, fam.owner, fam.child):
        response = await client.get(url, headers=bearer(user))
        assert response.status_code == status.HTTP_200_OK
        assert response.json() == patched.json()
    assert patched.json()["grade"] == "g2"
    assert patched.json()["language"] == "sl"


async def test_child_profile_read_is_scoped(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """Foreign and non-child ids are 404; a child cannot read a sibling."""
    fam = await make_family(dbsession)
    other = await make_family(dbsession)
    dbsession.add(make_child_profile(fam.child.id))
    dbsession.add(make_child_profile(other.child.id))
    sibling = await make_user(dbsession, fam.family.id, RoleCode.CHILD)
    dbsession.add(make_child_profile(sibling.id))
    await dbsession.flush()

    for target in (other.child.id, fam.parent.id, uuid.uuid4()):
        response = await client.get(
            f"{API}/children/{target}", headers=bearer(fam.owner)
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
    foreign = await client.get(
        f"{API}/children/{fam.child.id}", headers=bearer(other.child)
    )
    assert foreign.status_code == status.HTTP_404_NOT_FOUND
    anonymous = await client.get(f"{API}/children/{fam.child.id}")
    assert anonymous.status_code == status.HTTP_401_UNAUTHORIZED
    peer = await client.get(f"{API}/children/{sibling.id}", headers=bearer(fam.child))
    assert peer.status_code == status.HTTP_403_FORBIDDEN


async def test_family_users_show_telegram_and_child_profile(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """Members carry telegram_linked; only children carry a profile summary."""
    fam = await make_family(dbsession)
    fam.parent.telegram_id = 777
    dbsession.add(
        make_child_profile(
            fam.child.id, grade=Grade.G2, language=Language.SL, weekly_total=12
        )
    )
    await dbsession.flush()

    response = await client.get(f"{API}/family/users", headers=bearer(fam.owner))
    rows = {row["id"]: row for row in response.json()}

    assert response.status_code == status.HTTP_200_OK
    assert rows[str(fam.parent.id)]["telegram_linked"] is True
    assert rows[str(fam.owner.id)]["telegram_linked"] is False
    assert all("telegram_id" not in row for row in rows.values())
    assert rows[str(fam.owner.id)]["profile"] is None
    assert rows[str(fam.parent.id)]["profile"] is None
    assert rows[str(fam.child.id)]["profile"] == {
        "grade": "g2",
        "language": "sl",
        "weekly_total": 12,
    }


async def test_family_user_patch_returns_the_extended_member(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """PATCH /family/users/{id} answers with the same extra fields."""
    fam = await make_family(dbsession)
    dbsession.add(make_child_profile(fam.child.id, grade=Grade.G3))
    await dbsession.flush()

    response = await client.patch(
        f"{API}/family/users/{fam.child.id}",
        json={"is_active": True},
        headers=bearer(fam.owner),
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["telegram_linked"] is False
    assert response.json()["profile"]["grade"] == "g3"

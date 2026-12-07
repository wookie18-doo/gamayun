import time
import uuid

import pytest
from httpx import AsyncClient
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette import status

from app.config.settings import settings
from app.services.permissions import Role as RoleCode
from tests.fakes import FakeRedisService, sign_telegram_login
from tests.integration.api_helpers import API, bearer, unique_email
from tests.integration.conftest import BOT_TOKEN
from tests.integration.family_factories import make_family, make_user

_PASSWORD = "correct-horse-battery"  # noqa: S105
_UNKNOWN_CODE = "ZZZZ-ZZZZ"
_ATTEMPTS = 5
_DAY = 86400


def _payload(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "email": unique_email(),
        "password": _PASSWORD,
        "first_name": "Ann",
        "last_name": "Lee",
    }
    body.update(overrides)
    return body


async def _login(client: AsyncClient, email: str) -> dict[str, str]:
    response = await client.post(
        f"{API}/auth/login", json={"email": email, "password": _PASSWORD}
    )
    assert response.status_code == status.HTTP_200_OK
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def test_register_without_code_creates_family_owner(
    client: AsyncClient, api_env: FakeRedisService
) -> None:
    """Registration without a code makes a new family with an owner."""
    body = _payload()
    response = await client.post(f"{API}/users/register", json=body)
    assert response.status_code == status.HTTP_201_CREATED
    assert response.json()["username"] == "ann_lee"

    headers = await _login(client, str(body["email"]))
    me = (await client.get(f"{API}/me", headers=headers)).json()
    assert me["role"] == "owner"
    assert me["family_id"] == response.json()["family_id"]
    assert api_env.counters == {}


async def test_register_duplicate_email_conflicts(
    client: AsyncClient, api_env: FakeRedisService
) -> None:
    """A second registration with the same email is a 409."""
    body = _payload()
    first = await client.post(f"{API}/users/register", json=body)
    second = await client.post(f"{API}/users/register", json=body)
    assert first.status_code == status.HTTP_201_CREATED
    assert second.status_code == status.HTTP_409_CONFLICT


async def test_login_rejects_wrong_password(
    client: AsyncClient, api_env: FakeRedisService
) -> None:
    """Wrong credentials give 401 and no tokens."""
    body = _payload()
    await client.post(f"{API}/users/register", json=body)
    response = await client.post(
        f"{API}/auth/login", json={"email": body["email"], "password": "nope"}
    )
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_register_with_parent_invite_joins_family(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """A parent invite code puts the new user into the inviter's family."""
    fam = await make_family(dbsession)
    created = await client.post(
        f"{API}/invites", json={"role": "parent"}, headers=bearer(fam.owner)
    )
    code = created.json()["code"]

    body = _payload(invite_code=code)
    response = await client.post(f"{API}/users/register", json=body)
    assert response.status_code == status.HTTP_201_CREATED
    assert response.json()["family_id"] == str(fam.family.id)

    headers = await _login(client, str(body["email"]))
    me = (await client.get(f"{API}/me", headers=headers)).json()
    assert me["role"] == "parent"

    invites = (await client.get(f"{API}/invites", headers=bearer(fam.owner))).json()
    assert invites[0]["used_by"] == response.json()["id"]
    assert invites[0]["used_at"] is not None


async def test_invite_code_is_single_use(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """The second registration with the same code is a 404 and creates nothing."""
    fam = await make_family(dbsession)
    created = await client.post(
        f"{API}/invites", json={"role": "parent"}, headers=bearer(fam.owner)
    )
    code = created.json()["code"]
    first = await client.post(f"{API}/users/register", json=_payload(invite_code=code))
    retry = _payload(invite_code=code)
    second = await client.post(f"{API}/users/register", json=retry)
    assert first.status_code == status.HTTP_201_CREATED
    assert second.status_code == status.HTTP_404_NOT_FOUND
    login = await client.post(
        f"{API}/auth/login", json={"email": retry["email"], "password": _PASSWORD}
    )
    assert login.status_code == status.HTTP_401_UNAUTHORIZED


async def test_child_invite_cannot_register_a_parent(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """Only parent invites work for registration."""
    fam = await make_family(dbsession)
    created = await client.post(
        f"{API}/invites",
        json={"role": "child", "child_user_id": str(fam.child.id)},
        headers=bearer(fam.owner),
    )
    response = await client.post(
        f"{API}/users/register",
        json=_payload(invite_code=created.json()["code"]),
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_unknown_code_is_rate_limited(
    client: AsyncClient, api_env: FakeRedisService
) -> None:
    """Guessing codes is limited per client address."""
    statuses = [
        (
            await client.post(
                f"{API}/users/register", json=_payload(invite_code=_UNKNOWN_CODE)
            )
        ).status_code
        for _ in range(_ATTEMPTS + 1)
    ]
    assert statuses == [status.HTTP_404_NOT_FOUND] * _ATTEMPTS + [
        status.HTTP_429_TOO_MANY_REQUESTS
    ]


async def test_registration_conflict_keeps_invite_usable(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """A failed registration does not consume the invite."""
    fam = await make_family(dbsession)
    taken = await client.post(f"{API}/users/register", json=_payload())
    code = (
        await client.post(
            f"{API}/invites", json={"role": "parent"}, headers=bearer(fam.owner)
        )
    ).json()["code"]
    clash = await client.post(
        f"{API}/users/register",
        json=_payload(invite_code=code, email=taken.json()["email"]),
    )
    ok = await client.post(f"{API}/users/register", json=_payload(invite_code=code))
    assert clash.status_code == status.HTTP_409_CONFLICT
    assert ok.status_code == status.HTTP_201_CREATED


async def test_protected_routes_require_a_token(
    client: AsyncClient, api_env: FakeRedisService
) -> None:
    """Account routes reject anonymous requests."""
    missing = uuid.uuid4()
    calls = [
        client.get(f"{API}/me"),
        client.get(f"{API}/family"),
        client.get(f"{API}/invites"),
        client.post(f"{API}/me/telegram-link"),
        client.patch(f"{API}/children/{missing}", json={}),
    ]
    for call in calls:
        assert (await call).status_code == status.HTTP_401_UNAUTHORIZED


def _widget(telegram_id: int, **overrides: str) -> dict[str, str]:
    data = {
        "id": str(telegram_id),
        "first_name": "Ann",
        "auth_date": str(int(time.time())),
    }
    data.update(overrides)
    return sign_telegram_login(data, BOT_TOKEN)


async def _bound_user(
    session: AsyncSession, role: RoleCode, **overrides: object
) -> int:
    fam = await make_family(session)
    telegram_id = uuid.uuid4().int % 10**12
    await make_user(session, fam.family.id, role, telegram_id=telegram_id, **overrides)
    return telegram_id


async def test_telegram_login_issues_tokens(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """A valid widget payload of a bound parent returns a working token pair."""
    telegram_id = await _bound_user(dbsession, RoleCode.PARENT)
    response = await client.post(f"{API}/auth/telegram", json=_widget(telegram_id))
    assert response.status_code == status.HTTP_200_OK
    tokens = response.json()
    assert tokens["refresh_token"]
    me = await client.get(
        f"{API}/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}
    )
    assert me.json()["telegram_id"] == telegram_id
    refreshed = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refreshed.status_code == status.HTTP_200_OK


async def test_telegram_login_rejects_bad_signature(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """A forged or altered payload is a 401."""
    telegram_id = await _bound_user(dbsession, RoleCode.PARENT)
    forged = _widget(telegram_id)
    forged["first_name"] = "Mallory"
    other_bot = sign_telegram_login(
        {"id": str(telegram_id), "auth_date": str(int(time.time()))}, "1:other"
    )
    for body in (forged, other_bot):
        response = await client.post(f"{API}/auth/telegram", json=body)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_telegram_login_rejects_stale_auth_date(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """A correctly signed payload older than a day is a 401."""
    telegram_id = await _bound_user(dbsession, RoleCode.PARENT)
    stale = _widget(telegram_id, auth_date=str(int(time.time()) - 2 * _DAY))
    response = await client.post(f"{API}/auth/telegram", json=stale)
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_telegram_login_unknown_account_is_401(
    client: AsyncClient, api_env: FakeRedisService
) -> None:
    """A valid signature for an unbound Telegram account is a 401."""
    response = await client.post(f"{API}/auth/telegram", json=_widget(777_001))
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_telegram_login_inactive_user_is_401(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """A deactivated user cannot log in through Telegram."""
    telegram_id = await _bound_user(dbsession, RoleCode.PARENT, is_active=False)
    response = await client.post(f"{API}/auth/telegram", json=_widget(telegram_id))
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_telegram_login_rejects_children(
    client: AsyncClient, dbsession: AsyncSession, api_env: FakeRedisService
) -> None:
    """Children use the bot only; the panel login answers 403."""
    telegram_id = await _bound_user(dbsession, RoleCode.CHILD)
    response = await client.post(f"{API}/auth/telegram", json=_widget(telegram_id))
    assert response.status_code == status.HTTP_403_FORBIDDEN


async def test_telegram_login_without_bot_token_is_401(
    client: AsyncClient,
    dbsession: AsyncSession,
    api_env: FakeRedisService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unconfigured bot token never authenticates anyone."""
    telegram_id = await _bound_user(dbsession, RoleCode.PARENT)
    monkeypatch.setattr(settings, "tg_bot_token", "")
    response = await client.post(f"{API}/auth/telegram", json=_widget(telegram_id))
    assert response.status_code == status.HTTP_401_UNAUTHORIZED

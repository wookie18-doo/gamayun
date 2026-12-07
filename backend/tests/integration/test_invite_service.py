import hashlib
import hmac
import re
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.db.sql.models.family import Invite
from app.db.sql.models.users import User
from app.services.actor import Actor
from app.services.errors import (
    ConflictError,
    NotFoundError,
    PermissionDenied,
    RateLimitedError,
    ValidationError,
)
from app.services.invite_service import InviteService, normalize_code
from app.services.permissions import Role as RoleCode
from tests.fakes import FakeRedis
from tests.integration.family_factories import (
    FamilyFixture,
    actor_for,
    make_family,
    make_user,
)

_SECRET = "test-invite-secret"  # noqa: S105
_BOT = "gamayun_test_bot"
_CODE_RE = re.compile(r"^[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$")
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_UNKNOWN_CODE = "ZZZZ-ZZZZ"


@pytest.fixture(autouse=True)
def _invite_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "invite_secret", _SECRET)
    monkeypatch.setattr(settings, "tg_bot_username", _BOT)
    monkeypatch.setattr(settings, "invite_ttl_hours", 72)
    monkeypatch.setattr(settings, "invite_max_attempts_per_hour", 5)


def _service(session: AsyncSession, redis: FakeRedis | None = None) -> InviteService:
    return InviteService(session, redis or FakeRedis())


async def _row(session: AsyncSession, code: str) -> Invite:
    digest = hmac.new(
        _SECRET.encode(), normalize_code(code).encode(), hashlib.sha256
    ).hexdigest()
    result = await session.exec(select(Invite).where(Invite.code_hash == digest))
    return result.one()


async def _child_code(
    session: AsyncSession, fam: FamilyFixture, child: User | None = None
) -> str:
    target = child or fam.child
    created = await _service(session).create(
        actor_for(fam.owner), RoleCode.CHILD, target.id
    )
    return created.code


async def _parent_code(session: AsyncSession, fam: FamilyFixture) -> str:
    created = await _service(session).create(actor_for(fam.owner), RoleCode.PARENT)
    return created.code


def test_normalize_code() -> None:
    """Normalization is case, dash and look-alike insensitive."""
    assert normalize_code("ab-0o il") == "AB00" + "11"
    assert normalize_code("abcd-efgh") == "ABCDEFGH"
    assert normalize_code("lI0O") == "1100"


async def test_empty_secret_is_rejected(
    dbsession: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The service refuses to work without a secret."""
    monkeypatch.setattr(settings, "invite_secret", "")
    with pytest.raises(RuntimeError, match="INVITE_SECRET"):
        InviteService(dbsession, FakeRedis())


async def test_create_returns_code_link_and_qr(dbsession: AsyncSession) -> None:
    """A created invite has a formatted code, a deep link and a PNG QR."""
    fam = await make_family(dbsession)
    created = await _service(dbsession).create(actor_for(fam.owner), RoleCode.PARENT)
    assert _CODE_RE.match(created.code)
    raw = created.code.replace("-", "")
    assert created.deep_link == f"https://t.me/{_BOT}?start=inv_{raw}"
    assert created.qr_png.startswith(_PNG_MAGIC)


async def test_code_is_stored_only_as_keyed_hash(dbsession: AsyncSession) -> None:
    """The row holds HMAC-SHA256 of the code, never the code, with 72h ttl."""
    fam = await make_family(dbsession)
    code = await _parent_code(dbsession, fam)
    raw = code.replace("-", "")
    row = await _row(dbsession, code)
    expected = hmac.new(_SECRET.encode(), raw.encode(), hashlib.sha256).hexdigest()
    assert row.code_hash == expected
    assert row.code_hash not in {code, raw}
    assert row.family_id == fam.family.id
    assert row.created_by == fam.owner.id
    remaining = row.expires_at - datetime.now(UTC)
    assert timedelta(hours=71, minutes=59) < remaining <= timedelta(hours=72)


async def test_codes_are_unique(dbsession: AsyncSession) -> None:
    """Consecutive invites get different codes."""
    fam = await make_family(dbsession)
    codes = {await _parent_code(dbsession, fam) for _ in range(5)}
    assert len(codes) == 5


@pytest.mark.parametrize(
    ("actor_role", "invited", "allowed"),
    [
        (RoleCode.OWNER, RoleCode.PARENT, True),
        (RoleCode.PARENT, RoleCode.PARENT, False),
        (RoleCode.CHILD, RoleCode.PARENT, False),
        (RoleCode.OWNER, RoleCode.CHILD, True),
        (RoleCode.PARENT, RoleCode.CHILD, True),
        (RoleCode.CHILD, RoleCode.CHILD, False),
    ],
)
async def test_create_permissions(
    dbsession: AsyncSession,
    actor_role: RoleCode,
    invited: RoleCode,
    allowed: bool,
) -> None:
    """``invite:parent`` is owner-only; ``invite:child`` is owner and parent."""
    fam = await make_family(dbsession)
    child_id = fam.child.id if invited == RoleCode.CHILD else None
    call = _service(dbsession).create(
        actor_for(fam.by_role(actor_role)), invited, child_id
    )
    if allowed:
        assert _CODE_RE.match((await call).code)
    else:
        with pytest.raises(PermissionDenied):
            await call


@pytest.mark.parametrize("actor_role", list(RoleCode))
async def test_owner_role_can_never_be_invited(
    dbsession: AsyncSession, actor_role: RoleCode
) -> None:
    """No actor can create an owner invite."""
    fam = await make_family(dbsession)
    with pytest.raises(ValidationError):
        await _service(dbsession).create(
            actor_for(fam.by_role(actor_role)), RoleCode.OWNER
        )


async def test_create_requires_a_family(dbsession: AsyncSession) -> None:
    """The system actor has no family to invite into."""
    with pytest.raises(NotFoundError):
        await _service(dbsession).create(Actor.system(), RoleCode.PARENT)


async def test_child_invite_needs_child_user(dbsession: AsyncSession) -> None:
    """A child invite without a target is invalid."""
    fam = await make_family(dbsession)
    with pytest.raises(ValidationError):
        await _service(dbsession).create(actor_for(fam.owner), RoleCode.CHILD)


async def test_child_invite_target_must_be_a_child(dbsession: AsyncSession) -> None:
    """A child invite cannot target a parent."""
    fam = await make_family(dbsession)
    with pytest.raises(ValidationError):
        await _service(dbsession).create(
            actor_for(fam.owner), RoleCode.CHILD, fam.parent.id
        )


async def test_child_invite_target_from_other_family(dbsession: AsyncSession) -> None:
    """A child of another family is not visible."""
    fam = await make_family(dbsession)
    other = await make_family(dbsession)
    with pytest.raises(NotFoundError):
        await _service(dbsession).create(
            actor_for(fam.owner), RoleCode.CHILD, other.child.id
        )


async def test_parent_invite_rejects_child_user(dbsession: AsyncSession) -> None:
    """child_user_id only makes sense for child invites."""
    fam = await make_family(dbsession)
    with pytest.raises(ValidationError):
        await _service(dbsession).create(
            actor_for(fam.owner), RoleCode.PARENT, fam.child.id
        )


async def test_redeem_telegram_binds_child(dbsession: AsyncSession) -> None:
    """Redeeming binds the telegram id and consumes the invite."""
    fam = await make_family(dbsession)
    code = await _child_code(dbsession, fam)
    dto = await _service(dbsession).redeem_telegram(777, code)
    assert dto.id == fam.child.id
    assert dto.role == "child"
    assert dto.family_id == fam.family.id
    assert fam.child.telegram_id == 777
    row = await _row(dbsession, code)
    assert row.used_by == fam.child.id
    assert row.used_at is not None


async def test_redeem_telegram_accepts_sloppy_code(dbsession: AsyncSession) -> None:
    """Lowercase and dashless input works."""
    fam = await make_family(dbsession)
    code = await _child_code(dbsession, fam)
    dto = await _service(dbsession).redeem_telegram(778, code.replace("-", "").lower())
    assert dto.id == fam.child.id


async def test_redeem_unknown_code(dbsession: AsyncSession) -> None:
    """An unknown or malformed code is not found."""
    await make_family(dbsession)
    service = _service(dbsession)
    with pytest.raises(NotFoundError):
        await service.redeem_telegram(1, _UNKNOWN_CODE)
    with pytest.raises(NotFoundError):
        await service.redeem_telegram(1, "abc")


async def test_redeem_expired(dbsession: AsyncSession) -> None:
    """An expired invite is refused and not consumed."""
    fam = await make_family(dbsession)
    code = await _child_code(dbsession, fam)
    row = await _row(dbsession, code)
    row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await dbsession.flush()
    with pytest.raises(NotFoundError):
        await _service(dbsession).redeem_telegram(5, code)
    assert fam.child.telegram_id is None
    assert row.used_at is None


async def test_redeem_revoked(dbsession: AsyncSession) -> None:
    """A revoked invite is refused."""
    fam = await make_family(dbsession)
    code = await _child_code(dbsession, fam)
    row = await _row(dbsession, code)
    await _service(dbsession).revoke(actor_for(fam.owner), row.id)
    with pytest.raises(NotFoundError):
        await _service(dbsession).redeem_telegram(5, code)
    assert fam.child.telegram_id is None
    assert row.used_at is None


async def test_redeem_reuse(dbsession: AsyncSession) -> None:
    """A code works once."""
    fam = await make_family(dbsession)
    code = await _child_code(dbsession, fam)
    await _service(dbsession).redeem_telegram(10, code)
    with pytest.raises(NotFoundError):
        await _service(dbsession).redeem_telegram(11, code)
    assert fam.child.telegram_id == 10


async def test_redeem_telegram_rejects_parent_invite(
    dbsession: AsyncSession,
) -> None:
    """A parent invite cannot bind a telegram account."""
    fam = await make_family(dbsession)
    code = await _parent_code(dbsession, fam)
    with pytest.raises(NotFoundError):
        await _service(dbsession).redeem_telegram(12, code)
    assert (await _row(dbsession, code)).used_at is None


async def test_sixth_attempt_is_blocked_before_lookup(
    dbsession: AsyncSession,
) -> None:
    """After five attempts even a valid code is refused."""
    fam = await make_family(dbsession)
    code = await _child_code(dbsession, fam)
    redis = FakeRedis()
    service = _service(dbsession, redis)
    for _ in range(5):
        with pytest.raises(NotFoundError):
            await service.redeem_telegram(42, _UNKNOWN_CODE)
    with pytest.raises(RateLimitedError):
        await service.redeem_telegram(42, code)
    assert fam.child.telegram_id is None
    assert redis.counters["invite:attempts:tg:42"] == 6
    assert redis.ttls["invite:attempts:tg:42"] == 3600


async def test_attempts_are_counted_per_identifier(dbsession: AsyncSession) -> None:
    """Another telegram id is not affected by someone else's attempts."""
    fam = await make_family(dbsession)
    code = await _child_code(dbsession, fam)
    service = _service(dbsession)
    for _ in range(5):
        with pytest.raises(NotFoundError):
            await service.redeem_telegram(1, _UNKNOWN_CODE)
    dto = await service.redeem_telegram(2, code)
    assert dto.id == fam.child.id


async def test_telegram_bound_to_another_user(dbsession: AsyncSession) -> None:
    """A telegram account of another user cannot be taken over."""
    fam = await make_family(dbsession)
    await make_user(dbsession, fam.family.id, RoleCode.CHILD, telegram_id=999)
    code = await _child_code(dbsession, fam)
    with pytest.raises(ConflictError):
        await _service(dbsession).redeem_telegram(999, code)
    assert fam.child.telegram_id is None
    assert (await _row(dbsession, code)).used_at is None


async def test_child_rebinds_to_new_telegram(dbsession: AsyncSession) -> None:
    """A new code for the same child overwrites the telegram id."""
    fam = await make_family(dbsession)
    service = _service(dbsession)
    await service.redeem_telegram(100, await _child_code(dbsession, fam))
    assert fam.child.telegram_id == 100
    await service.redeem_telegram(200, await _child_code(dbsession, fam))
    assert fam.child.telegram_id == 200


async def test_redeem_registration_consumes_via_mark_used(
    dbsession: AsyncSession,
) -> None:
    """Registration validates first, then consumes with the created user."""
    fam = await make_family(dbsession)
    code = await _parent_code(dbsession, fam)
    service = _service(dbsession)
    grant = await service.redeem_registration(code, "1.2.3.4")
    row = await _row(dbsession, code)
    assert grant.family_id == fam.family.id
    assert grant.role_id == row.role_id
    assert grant.invite_id == row.id
    assert row.used_at is None
    assert grant.invite_id is not None
    newcomer = await make_user(dbsession, fam.family.id, RoleCode.PARENT)
    await service.mark_used(grant.invite_id, newcomer.id)
    assert row.used_by == newcomer.id
    assert row.used_at is not None
    with pytest.raises(NotFoundError):
        await service.redeem_registration(code, "1.2.3.4")
    with pytest.raises(ConflictError):
        await service.mark_used(grant.invite_id, newcomer.id)


async def test_redeem_registration_rejects_child_invite(
    dbsession: AsyncSession,
) -> None:
    """Only parent invites open registration."""
    fam = await make_family(dbsession)
    code = await _child_code(dbsession, fam)
    with pytest.raises(NotFoundError):
        await _service(dbsession).redeem_registration(code, "1.2.3.4")
    assert (await _row(dbsession, code)).used_at is None


async def test_redeem_registration_is_rate_limited(dbsession: AsyncSession) -> None:
    """Registration attempts are limited per identifier too."""
    fam = await make_family(dbsession)
    code = await _parent_code(dbsession, fam)
    service = _service(dbsession)
    for _ in range(5):
        with pytest.raises(NotFoundError):
            await service.redeem_registration(_UNKNOWN_CODE, "9.9.9.9")
    with pytest.raises(RateLimitedError):
        await service.redeem_registration(code, "9.9.9.9")


async def test_mark_used_unknown_invite(dbsession: AsyncSession) -> None:
    """Consuming a missing invite fails."""
    fam = await make_family(dbsession)
    with pytest.raises(NotFoundError):
        await _service(dbsession).mark_used(uuid.uuid4(), fam.parent.id)


async def test_revoke_permissions_and_state(dbsession: AsyncSession) -> None:
    """Revoking follows the creation permission and rejects used invites."""
    fam = await make_family(dbsession)
    parent_row = await _row(dbsession, await _parent_code(dbsession, fam))
    child_code = await _child_code(dbsession, fam)
    child_row = await _row(dbsession, child_code)
    service = _service(dbsession)
    with pytest.raises(PermissionDenied):
        await service.revoke(actor_for(fam.parent), parent_row.id)
    await service.revoke(actor_for(fam.parent), child_row.id)
    assert child_row.revoked_at is not None
    await service.revoke(actor_for(fam.owner), parent_row.id)
    assert parent_row.revoked_at is not None
    used_code = await _child_code(dbsession, fam)
    used = await _row(dbsession, used_code)
    await service.redeem_telegram(31, used_code)
    with pytest.raises(ConflictError):
        await service.revoke(actor_for(fam.owner), used.id)


async def test_revoke_foreign_invite_not_found(dbsession: AsyncSession) -> None:
    """An invite of another family is invisible."""
    fam = await make_family(dbsession)
    other = await make_family(dbsession)
    row = await _row(dbsession, await _parent_code(dbsession, other))
    with pytest.raises(NotFoundError):
        await _service(dbsession).revoke(actor_for(fam.owner), row.id)
    assert row.revoked_at is None


async def test_list_is_family_scoped_and_shows_usage(
    dbsession: AsyncSession,
) -> None:
    """The list has own invites only, with used_by and used_at."""
    fam = await make_family(dbsession)
    other = await make_family(dbsession)
    await _parent_code(dbsession, other)
    code = await _child_code(dbsession, fam)
    await _parent_code(dbsession, fam)
    service = _service(dbsession)
    await service.redeem_telegram(55, code)
    items = await service.list(actor_for(fam.parent))
    assert {item.role for item in items} == {"parent", "child"}
    assert len(items) == 2
    used = next(item for item in items if item.role == "child")
    assert used.used_by == fam.child.id
    assert used.used_at is not None
    assert used.target_user_id == fam.child.id
    assert used.created_by == fam.owner.id


async def test_list_denied_for_child(dbsession: AsyncSession) -> None:
    """Children cannot list invites."""
    fam = await make_family(dbsession)
    with pytest.raises(PermissionDenied):
        await _service(dbsession).list(actor_for(fam.child))


async def test_expire_stale_deletes_only_unused_expired(
    dbsession: AsyncSession,
) -> None:
    """Expired unused rows go; used and live ones stay."""
    fam = await make_family(dbsession)
    stale = await _row(dbsession, await _parent_code(dbsession, fam))
    live = await _row(dbsession, await _parent_code(dbsession, fam))
    used = await _row(dbsession, await _parent_code(dbsession, fam))
    past = datetime.now(UTC) - timedelta(hours=1)
    stale.expires_at = past
    used.expires_at = past
    used.used_at = past
    used.used_by = fam.parent.id
    await dbsession.flush()
    stale_id, live_id, used_id = stale.id, live.id, used.id
    deleted = await _service(dbsession).expire_stale(Actor.system())
    assert deleted == 1
    dbsession.expire_all()
    result = await dbsession.exec(
        select(Invite.id).where(Invite.family_id == fam.family.id)
    )
    remaining = set(result.all())
    assert remaining == {live_id, used_id}
    assert stale_id not in remaining


async def test_expire_stale_is_system_only(dbsession: AsyncSession) -> None:
    """Users cannot trigger cleanup."""
    fam = await make_family(dbsession)
    with pytest.raises(PermissionDenied):
        await _service(dbsession).expire_stale(actor_for(fam.owner))


async def test_telegram_unique_race_becomes_conflict(
    dbsession: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A unique violation after a passed pre-check is a ConflictError."""
    fam = await make_family(dbsession)
    await make_user(dbsession, fam.family.id, RoleCode.CHILD, telegram_id=888)
    code = await _child_code(dbsession, fam)
    service = _service(dbsession)

    async def no_owners(*_: object, **__: object) -> list[User]:
        return []

    monkeypatch.setattr(service.users, "retrieve", no_owners)
    with pytest.raises(ConflictError):
        await service.redeem_telegram(888, code)
    assert (await _row(dbsession, code)).used_at is None


async def test_redeem_telegram_rejects_inactive_child(
    dbsession: AsyncSession,
) -> None:
    """An inactive child cannot be bound; the error is uniform."""
    fam = await make_family(dbsession)
    code = await _child_code(dbsession, fam)
    fam.child.is_active = False
    await dbsession.flush()
    with pytest.raises(NotFoundError):
        await _service(dbsession).redeem_telegram(321, code)
    assert fam.child.telegram_id is None


async def test_create_requires_bot_username(
    dbsession: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Links cannot be built without the bot username."""
    fam = await make_family(dbsession)
    monkeypatch.setattr(settings, "tg_bot_username", "")
    with pytest.raises(RuntimeError, match="TG_BOT_USERNAME"):
        await _service(dbsession).create(actor_for(fam.owner), RoleCode.PARENT)


async def test_counter_without_ttl_gets_ttl_again() -> None:
    """A counter that lost its ttl is given one on the next hit."""
    redis = FakeRedis()
    key = "invite:attempts:x"
    await redis.incr_with_ttl(key, 3600)
    del redis.ttls[key]
    assert await redis.incr_with_ttl(key, 3600) == 2
    assert redis.ttls[key] == 3600

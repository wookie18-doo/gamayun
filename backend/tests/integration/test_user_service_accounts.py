import re
from collections.abc import Mapping
from typing import Any

import pytest
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.db.sql.models.enums import Grade, Language
from app.db.sql.models.family import ChildProfile
from app.db.sql.models.role_based import Role
from app.db.sql.models.users import User
from app.services.actor import Actor
from app.services.auth_service import verify_secret
from app.services.dto.invite import InviteGrant
from app.services.email_sender import EmailReason
from app.services.errors import (
    ConflictError,
    NotFoundError,
    PermissionDenied,
    ValidationError,
)
from app.services.permissions import Role as RoleCode
from app.services.user_service import UserService
from tests.integration.family_factories import actor_for, make_family

USERNAME_MAX = 150
EMAIL_MAX = 320


class FakeEmailSender:
    """EmailSender that records what it was asked to send."""

    def __init__(self) -> None:
        self.sent: list[tuple[EmailReason, str]] = []

    async def send(
        self, reason: EmailReason, to: str, context: Mapping[str, Any]
    ) -> None:
        """
        Record a send call.

        :param reason: why the email is sent.
        :param to: recipient address.
        :param context: template variables.
        """
        self.sent.append((reason, to))


def _service(session: AsyncSession) -> tuple[UserService, FakeEmailSender]:
    sender = FakeEmailSender()
    return UserService(session, sender), sender


async def _role_name(session: AsyncSession, role_id: int) -> str:
    return (await session.exec(select(Role.name).where(Role.id == role_id))).one()


async def _register(service: UserService, email: str, **kwargs: Any) -> User:
    return await service.register(
        email, "secret-pass", first_name="Иван", last_name="Петров", **kwargs
    )


async def test_register_without_grant_creates_family_and_owner(
    dbsession: AsyncSession,
) -> None:
    """Registering without an invite makes a family owned by the new user."""
    service, sender = _service(dbsession)
    user = await _register(service, "ivan@example.com")
    assert user.username == "ivan_petrov"
    assert await _role_name(dbsession, user.role_id) == RoleCode.OWNER
    assert not user.is_verified
    assert sender.sent == [(EmailReason.VERIFY_EMAIL, "ivan@example.com")]


async def test_register_with_grant_joins_family(dbsession: AsyncSession) -> None:
    """Registering with a grant joins the granted family with the granted role."""
    fam = await make_family(dbsession)
    service, _ = _service(dbsession)
    grant = InviteGrant(family_id=fam.family.id, role_id=fam.parent.role_id)
    user = await _register(service, "dad@example.com", grant=grant)
    assert user.family_id == fam.family.id
    assert await _role_name(dbsession, user.role_id) == RoleCode.PARENT


async def test_register_username_collisions_get_suffix(
    dbsession: AsyncSession,
) -> None:
    """Same name three times gives ``x``, ``x_2`` and ``x_3``."""
    service, _ = _service(dbsession)
    names = [
        (await _register(service, f"ivan{i}@example.com")).username for i in range(3)
    ]
    assert names == ["ivan_petrov", "ivan_petrov_2", "ivan_petrov_3"]


async def test_register_keeps_explicit_username(dbsession: AsyncSession) -> None:
    """A username chosen by the user is used as is."""
    service, _ = _service(dbsession)
    user = await _register(service, "ivan@example.com", username="vanya")
    assert user.username == "vanya"


async def test_register_explicit_username_conflict(dbsession: AsyncSession) -> None:
    """A taken explicit username is a conflict and keeps the session usable."""
    service, _ = _service(dbsession)
    await _register(service, "a@example.com", username="vanya")
    with pytest.raises(ConflictError):
        await _register(service, "b@example.com", username="vanya")
    assert (await _register(service, "c@example.com")).username == "ivan_petrov"


async def test_register_duplicate_email_is_conflict(dbsession: AsyncSession) -> None:
    """A taken email is a conflict, not a username retry loop."""
    service, _ = _service(dbsession)
    await _register(service, "ivan@example.com")
    with pytest.raises(ConflictError):
        await _register(service, "ivan@example.com")


async def test_register_retries_after_lost_username_race(
    dbsession: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An IntegrityError on the username retries with the next free suffix."""
    service, _ = _service(dbsession)
    await _register(service, "first@example.com")
    real = service.dao.taken_usernames
    calls = 0

    async def stale(base: str) -> set[str]:
        nonlocal calls
        calls += 1
        return set() if calls == 1 else await real(base)

    monkeypatch.setattr(service.dao, "taken_usernames", stale)
    user = await _register(service, "second@example.com")
    assert user.username == "ivan_petrov_2"
    assert calls == 2


async def test_register_rejects_child_domain_email(dbsession: AsyncSession) -> None:
    """The child email domain can't be used for a panel registration."""
    service, sender = _service(dbsession)
    with pytest.raises(ValidationError):
        await _register(service, f"x@{settings.child_email_domain}")
    assert sender.sent == []


async def test_parent_creates_child(dbsession: AsyncSession) -> None:
    """A parent creates a verified child with profile, role and family."""
    fam = await make_family(dbsession)
    service, sender = _service(dbsession)
    dto = await service.create_child(actor_for(fam.parent), "Иван", "Петров", Grade.G3)
    assert dto.role == RoleCode.CHILD
    assert dto.family_id == fam.family.id
    assert dto.username == "ivan_petrov"
    assert dto.is_verified
    assert re.fullmatch(
        rf"ivan_[0-9a-f]{{32}}@{re.escape(settings.child_email_domain)}", dto.email
    )
    assert dto.email == f"ivan_{dto.id.hex}@{settings.child_email_domain}"
    user = await dbsession.get(User, dto.id)
    assert user is not None
    assert user.is_verified
    assert await _role_name(dbsession, user.role_id) == RoleCode.CHILD
    profile = await dbsession.get(ChildProfile, dto.id)
    assert profile is not None
    assert profile.grade == Grade.G3
    assert profile.language == Language.RU
    assert profile.weekly_total == 10
    assert sender.sent == []


async def test_child_password_is_unusable(dbsession: AsyncSession) -> None:
    """The stored hash is a real hash that no guessable password matches."""
    fam = await make_family(dbsession)
    service, _ = _service(dbsession)
    dto = await service.create_child(actor_for(fam.owner), "Žiga", "Novak", Grade.G1)
    user = await dbsession.get(User, dto.id)
    assert user is not None
    assert user.hashed_password.startswith("$2")
    assert not verify_secret("", user.hashed_password)
    assert not verify_secret(dto.email, user.hashed_password)
    assert dto.email.startswith("ziga_")


async def test_child_username_collisions(dbsession: AsyncSession) -> None:
    """Children with the same name get suffixed usernames."""
    fam = await make_family(dbsession)
    service, _ = _service(dbsession)
    actor = actor_for(fam.parent)
    names = [
        (await service.create_child(actor, "Анна", "Кох", Grade.G1)).username  # noqa: RUF001
        for _ in range(3)
    ]
    assert names == ["anna_kokh", "anna_kokh_2", "anna_kokh_3"]


async def test_child_username_collides_with_parent_registration(
    dbsession: AsyncSession,
) -> None:
    """Child usernames share one namespace with registered users."""
    fam = await make_family(dbsession)
    service, _ = _service(dbsession)
    await _register(service, "ivan@example.com")
    dto = await service.create_child(actor_for(fam.parent), "Иван", "Петров", Grade.G1)
    assert dto.username == "ivan_petrov_2"


async def test_child_cannot_create_child(dbsession: AsyncSession) -> None:
    """A child lacks ``child:manage``."""
    fam = await make_family(dbsession)
    service, _ = _service(dbsession)
    with pytest.raises(PermissionDenied):
        await service.create_child(actor_for(fam.child), "A", "B", Grade.G1)


async def test_foreign_family_actor_is_not_found(dbsession: AsyncSession) -> None:
    """An actor claiming another family's id sees nothing and creates nothing."""
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    service, _ = _service(dbsession)
    actor = Actor(user_id=mine.parent.id, family_id=other.family.id, via="api")
    with pytest.raises(NotFoundError):
        await service.create_child(actor, "Иван", "Петров", Grade.G1)
    found = await dbsession.exec(select(User).where(User.username == "ivan_petrov"))
    assert found.first() is None


async def test_actor_without_family_is_not_found(dbsession: AsyncSession) -> None:
    """The system actor has no family to add a child to."""
    service, _ = _service(dbsession)
    with pytest.raises(NotFoundError):
        await service.create_child(Actor.system(), "A", "B", Grade.G1)


async def test_blank_child_name_is_rejected(dbsession: AsyncSession) -> None:
    """A blank name is a validation error."""
    fam = await make_family(dbsession)
    service, _ = _service(dbsession)
    with pytest.raises(ValidationError):
        await service.create_child(actor_for(fam.parent), "  ", "B", Grade.G1)


async def test_register_duplicate_phone_is_conflict(dbsession: AsyncSession) -> None:
    """A taken phone fails fast with a clear conflict."""
    service, sender = _service(dbsession)
    await _register(service, "a@example.com", phone="+10000000001")
    sent_before = len(sender.sent)
    with pytest.raises(ConflictError, match="phone"):
        await _register(service, "b@example.com", phone="+10000000001")
    assert len(sender.sent) == sent_before


async def test_register_with_max_length_names(dbsession: AsyncSession) -> None:
    """150-char names give a username that fits and still takes a suffix."""
    service, _ = _service(dbsession)
    first, last = "Щ" * 150, "Ж" * 150
    users = [
        await service.register(
            f"long{i}@example.com", "secret-pass", first_name=first, last_name=last
        )
        for i in range(2)
    ]
    assert all(len(user.username) <= USERNAME_MAX for user in users)
    assert users[0].username != users[1].username
    assert users[1].username.endswith("_2")


async def test_child_with_max_length_names(dbsession: AsyncSession) -> None:
    """150-char names give a username and email within column limits."""
    fam = await make_family(dbsession)
    service, _ = _service(dbsession)
    actor = actor_for(fam.parent)
    dtos = [
        await service.create_child(actor, "Щ" * 150, "Ж" * 150, Grade.G1)
        for _ in range(2)
    ]
    for dto in dtos:
        assert len(dto.username) <= USERNAME_MAX
        assert len(dto.email) <= EMAIL_MAX
        assert dto.email.endswith(f"@{settings.child_email_domain}")
    assert dtos[1].username.endswith("_2")

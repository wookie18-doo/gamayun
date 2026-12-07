import uuid

import pytest
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.sql.models.family import ChildProfile, ChildReminder, Family, Invite
from app.db.sql.models.users import User
from app.services.actor import Actor
from app.services.errors import (
    ConflictError,
    NotFoundError,
    PermissionDenied,
    ValidationError,
)
from app.services.family_service import FamilyService
from app.services.permissions import Role as RoleCode
from tests.integration.family_factories import (
    actor_for,
    make_child_profile,
    make_child_reminder,
    make_family,
    make_invite,
    make_user,
)

_DENIED_FOR_MEMBER_MANAGE = [RoleCode.PARENT, RoleCode.CHILD]


async def _user_exists(session: AsyncSession, user_id: uuid.UUID) -> bool:
    result = await session.exec(select(User.id).where(User.id == user_id))
    return result.first() is not None


@pytest.mark.parametrize("role", list(RoleCode))
async def test_get_allowed_for_every_role(
    dbsession: AsyncSession, role: RoleCode
) -> None:
    """Any member can read their own family."""
    fam = await make_family(dbsession)
    dto = await FamilyService(dbsession).get(actor_for(fam.by_role(role)))
    assert dto.id == fam.family.id
    assert dto.name == "Test"


async def test_get_system_actor_has_no_family(dbsession: AsyncSession) -> None:
    """The system actor has no family of its own."""
    with pytest.raises(NotFoundError):
        await FamilyService(dbsession).get(Actor.system())


async def test_get_does_not_leak_foreign_family(dbsession: AsyncSession) -> None:
    """Each actor only sees their own family."""
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    other.family.name = "Other"
    await dbsession.flush()
    dto = await FamilyService(dbsession).get(actor_for(mine.owner))
    assert dto.id == mine.family.id


async def test_update_by_owner(dbsession: AsyncSession) -> None:
    """The owner can change name and timezone."""
    fam = await make_family(dbsession)
    dto = await FamilyService(dbsession).update(
        actor_for(fam.owner), "  Новые  ", "Europe/Berlin"
    )
    assert (dto.name, dto.timezone) == ("Новые", "Europe/Berlin")
    stored = await dbsession.get(Family, fam.family.id)
    assert stored is not None
    assert stored.timezone == "Europe/Berlin"


@pytest.mark.parametrize("role", [RoleCode.PARENT, RoleCode.CHILD])
async def test_update_denied_for_non_owner(
    dbsession: AsyncSession, role: RoleCode
) -> None:
    """Parent and child lack family:manage."""
    fam = await make_family(dbsession)
    with pytest.raises(PermissionDenied):
        await FamilyService(dbsession).update(actor_for(fam.by_role(role)), "X", "UTC")
    assert fam.family.name == "Test"


@pytest.mark.parametrize(("name", "tz"), [("   ", "UTC"), ("X", "Nowhere/City")])
async def test_update_validates_input(
    dbsession: AsyncSession, name: str, tz: str
) -> None:
    """Blank names and unknown timezones are rejected."""
    fam = await make_family(dbsession)
    with pytest.raises(ValidationError):
        await FamilyService(dbsession).update(actor_for(fam.owner), name, tz)


@pytest.mark.parametrize("role", [RoleCode.OWNER, RoleCode.PARENT])
async def test_list_users_for_owner_and_parent(
    dbsession: AsyncSession, role: RoleCode
) -> None:
    """Owner and parent see only their family's members with role codes."""
    fam = await make_family(dbsession)
    await make_family(dbsession)
    users = await FamilyService(dbsession).list_users(actor_for(fam.by_role(role)))
    assert {u.id: u.role for u in users} == {
        fam.owner.id: "owner",
        fam.parent.id: "parent",
        fam.child.id: "child",
    }


async def test_list_users_denied_for_child(dbsession: AsyncSession) -> None:
    """A child cannot list family members."""
    fam = await make_family(dbsession)
    with pytest.raises(PermissionDenied):
        await FamilyService(dbsession).list_users(actor_for(fam.child))


async def test_update_user_changes_role_and_activity(
    dbsession: AsyncSession,
) -> None:
    """The owner can change another member's role and deactivate them."""
    fam = await make_family(dbsession)
    service = FamilyService(dbsession)
    dto = await service.update_user(
        actor_for(fam.owner), fam.parent.id, role=RoleCode.OWNER
    )
    assert dto.role == "owner"
    dto = await service.update_user(actor_for(fam.owner), fam.child.id, is_active=False)
    assert (dto.role, dto.is_active) == ("child", False)
    assert fam.child.is_active is False


async def test_update_user_without_changes_is_noop(
    dbsession: AsyncSession,
) -> None:
    """Passing neither role nor is_active returns the member unchanged."""
    fam = await make_family(dbsession)
    dto = await FamilyService(dbsession).update_user(
        actor_for(fam.owner), fam.parent.id
    )
    assert (dto.role, dto.is_active) == ("parent", True)


@pytest.mark.parametrize("role", _DENIED_FOR_MEMBER_MANAGE)
async def test_update_user_denied_without_member_manage(
    dbsession: AsyncSession, role: RoleCode
) -> None:
    """Parent and child lack member:manage."""
    fam = await make_family(dbsession)
    with pytest.raises(PermissionDenied):
        await FamilyService(dbsession).update_user(
            actor_for(fam.by_role(role)), fam.child.id, is_active=False
        )
    assert fam.child.is_active is True


async def test_update_user_foreign_user_is_not_found(
    dbsession: AsyncSession,
) -> None:
    """A user of another family looks nonexistent."""
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    with pytest.raises(NotFoundError):
        await FamilyService(dbsession).update_user(
            actor_for(mine.owner), other.child.id, is_active=False
        )
    assert other.child.is_active is True


@pytest.mark.parametrize(
    ("role", "is_active"),
    [(RoleCode.PARENT, None), (None, False), (RoleCode.CHILD, False)],
)
async def test_last_owner_cannot_lose_ownership(
    dbsession: AsyncSession, role: RoleCode | None, is_active: bool | None
) -> None:
    """The only active owner can neither be demoted nor deactivated."""
    fam = await make_family(dbsession)
    with pytest.raises(ConflictError):
        await FamilyService(dbsession).update_user(
            actor_for(fam.owner), fam.owner.id, role=role, is_active=is_active
        )
    assert fam.owner.is_active is True


async def test_owner_can_demote_self_with_second_owner(
    dbsession: AsyncSession,
) -> None:
    """With another active owner present, demotion is allowed."""
    fam = await make_family(dbsession)
    await make_user(dbsession, fam.family.id, RoleCode.OWNER)
    dto = await FamilyService(dbsession).update_user(
        actor_for(fam.owner), fam.owner.id, role=RoleCode.PARENT
    )
    assert dto.role == "parent"


async def test_inactive_second_owner_does_not_count(
    dbsession: AsyncSession,
) -> None:
    """A deactivated owner is not a spare owner."""
    fam = await make_family(dbsession)
    await make_user(dbsession, fam.family.id, RoleCode.OWNER, is_active=False)
    with pytest.raises(ConflictError):
        await FamilyService(dbsession).update_user(
            actor_for(fam.owner), fam.owner.id, role=RoleCode.PARENT
        )


async def test_remove_user_deletes_member_and_data(
    dbsession: AsyncSession,
) -> None:
    """Removing a child deletes the user, profile and referencing invites."""
    fam = await make_family(dbsession)
    dbsession.add(make_child_profile(fam.child.id))
    dbsession.add(make_child_reminder(fam.child.id))
    dbsession.add(
        make_invite(
            fam.family.id,
            fam.parent.role_id,
            fam.owner.id,
            target_user_id=fam.child.id,
        )
    )
    await dbsession.flush()
    child_id = fam.child.id
    await FamilyService(dbsession).remove_user(actor_for(fam.owner), child_id)
    assert not await _user_exists(dbsession, child_id)
    profiles = await dbsession.exec(
        select(ChildProfile).where(ChildProfile.user_id == child_id)
    )
    assert profiles.first() is None
    assert await _user_exists(dbsession, fam.parent.id)


@pytest.mark.parametrize("role", _DENIED_FOR_MEMBER_MANAGE)
async def test_remove_user_denied_without_member_manage(
    dbsession: AsyncSession, role: RoleCode
) -> None:
    """Parent and child cannot remove members."""
    fam = await make_family(dbsession)
    with pytest.raises(PermissionDenied):
        await FamilyService(dbsession).remove_user(
            actor_for(fam.by_role(role)), fam.child.id
        )
    assert await _user_exists(dbsession, fam.child.id)


async def test_remove_user_foreign_user_is_not_found(
    dbsession: AsyncSession,
) -> None:
    """A user of another family cannot be removed."""
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    other_child_id = other.child.id
    with pytest.raises(NotFoundError):
        await FamilyService(dbsession).remove_user(
            actor_for(mine.owner), other_child_id
        )
    assert await _user_exists(dbsession, other_child_id)


async def test_last_owner_cannot_be_removed(dbsession: AsyncSession) -> None:
    """The only active owner cannot remove themselves."""
    fam = await make_family(dbsession)
    with pytest.raises(ConflictError):
        await FamilyService(dbsession).remove_user(actor_for(fam.owner), fam.owner.id)
    assert await _user_exists(dbsession, fam.owner.id)


async def test_owner_can_be_removed_with_second_owner(
    dbsession: AsyncSession,
) -> None:
    """With another active owner present, an owner can be removed."""
    fam = await make_family(dbsession)
    await make_user(dbsession, fam.family.id, RoleCode.OWNER)
    owner_id = fam.owner.id
    await FamilyService(dbsession).remove_user(actor_for(fam.owner), owner_id)
    assert not await _user_exists(dbsession, owner_id)


async def test_delete_removes_family_and_members_only(
    dbsession: AsyncSession,
) -> None:
    """Deleting a family removes it and its members, not other families."""
    fam = await make_family(dbsession)
    other = await make_family(dbsession)
    family_id = fam.family.id
    member_ids = [fam.owner.id, fam.parent.id, fam.child.id]
    await FamilyService(dbsession).delete(actor_for(fam.owner))
    families = await dbsession.exec(select(Family.id).where(Family.id == family_id))
    assert families.first() is None
    for member_id in member_ids:
        assert not await _user_exists(dbsession, member_id)
    assert await _user_exists(dbsession, other.owner.id)


@pytest.mark.parametrize("role", _DENIED_FOR_MEMBER_MANAGE)
async def test_delete_denied_for_non_owner(
    dbsession: AsyncSession, role: RoleCode
) -> None:
    """Parent and child cannot delete the family."""
    fam = await make_family(dbsession)
    with pytest.raises(PermissionDenied):
        await FamilyService(dbsession).delete(actor_for(fam.by_role(role)))
    assert await _user_exists(dbsession, fam.owner.id)


async def _count(session: AsyncSession, model: type, **where: object) -> int:
    query = select(model)
    for field, value in where.items():
        query = query.where(getattr(model, field) == value)
    return len((await session.exec(query)).all())


async def test_delete_removes_invites_profiles_reminders(
    dbsession: AsyncSession,
) -> None:
    """Family deletion cascades through invites, profiles and reminders."""
    fam = await make_family(dbsession)
    dbsession.add(make_child_profile(fam.child.id))
    dbsession.add(make_child_reminder(fam.child.id))
    dbsession.add(
        make_invite(
            fam.family.id,
            fam.parent.role_id,
            fam.owner.id,
            used_by=fam.parent.id,
        )
    )
    await dbsession.flush()
    child_id, family_id = fam.child.id, fam.family.id
    await FamilyService(dbsession).delete(actor_for(fam.owner))
    assert await _count(dbsession, ChildProfile, user_id=child_id) == 0
    assert await _count(dbsession, ChildReminder, child_id=child_id) == 0
    assert await _count(dbsession, Invite, family_id=family_id) == 0


async def test_system_actor_has_no_family_for_every_method(
    dbsession: AsyncSession,
) -> None:
    """The system actor is rejected by methods acting on the own family."""
    fam = await make_family(dbsession)
    service = FamilyService(dbsession)
    system = Actor.system()
    with pytest.raises(NotFoundError):
        await service.update(system, "X", "UTC")
    with pytest.raises(NotFoundError):
        await service.list_users(system)
    with pytest.raises(NotFoundError):
        await service.update_user(system, fam.child.id, is_active=False)
    with pytest.raises(NotFoundError):
        await service.remove_user(system, fam.child.id)
    with pytest.raises(NotFoundError):
        await service.delete(system)


async def test_forged_family_actor_is_not_found(dbsession: AsyncSession) -> None:
    """An actor whose family differs from the stored user family is refused."""
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    forged = Actor(user_id=mine.owner.id, family_id=other.family.id, via="api")
    service = FamilyService(dbsession)
    with pytest.raises(NotFoundError):
        await service.get(forged)
    with pytest.raises(NotFoundError):
        await service.update(forged, "X", "UTC")
    with pytest.raises(NotFoundError):
        await service.list_users(forged)
    with pytest.raises(NotFoundError):
        await service.delete(forged)
    assert await _user_exists(dbsession, other.owner.id)


async def test_inactive_actor_is_denied_everywhere(
    dbsession: AsyncSession,
) -> None:
    """A deactivated owner cannot read or change anything."""
    fam = await make_family(dbsession)
    await make_user(dbsession, fam.family.id, RoleCode.OWNER)
    fam.owner.is_active = False
    await dbsession.flush()
    actor = actor_for(fam.owner)
    service = FamilyService(dbsession)
    with pytest.raises(PermissionDenied):
        await service.get(actor)
    with pytest.raises(PermissionDenied):
        await service.update(actor, "X", "UTC")
    with pytest.raises(PermissionDenied):
        await service.list_users(actor)
    with pytest.raises(PermissionDenied):
        await service.update_user(actor, fam.child.id, is_active=False)
    with pytest.raises(PermissionDenied):
        await service.remove_user(actor, fam.child.id)
    with pytest.raises(PermissionDenied):
        await service.delete(actor)


async def test_sole_inactive_owner_can_be_removed(
    dbsession: AsyncSession,
) -> None:
    """Removing an owner who is already inactive is not blocked."""
    fam = await make_family(dbsession)
    ghost = await make_user(dbsession, fam.family.id, RoleCode.OWNER, is_active=False)
    ghost_id = ghost.id
    await FamilyService(dbsession).remove_user(actor_for(fam.owner), ghost_id)
    assert not await _user_exists(dbsession, ghost_id)


@pytest.mark.parametrize("target", [RoleCode.PARENT, RoleCode.CHILD])
@pytest.mark.parametrize("role", list(RoleCode))
async def test_member_management_role_matrix(
    dbsession: AsyncSession, role: RoleCode, target: RoleCode
) -> None:
    """Only the owner may update or remove parent and child targets."""
    fam = await make_family(dbsession)
    actor = actor_for(fam.by_role(role))
    target_id = fam.by_role(target).id
    service = FamilyService(dbsession)
    if role == RoleCode.OWNER:
        dto = await service.update_user(actor, target_id, is_active=False)
        assert dto.is_active is False
        await service.remove_user(actor, target_id)
        assert not await _user_exists(dbsession, target_id)
        return
    with pytest.raises(PermissionDenied):
        await service.update_user(actor, target_id, is_active=False)
    with pytest.raises(PermissionDenied):
        await service.remove_user(actor, target_id)
    assert await _user_exists(dbsession, target_id)


async def test_update_rejects_too_long_values(dbsession: AsyncSession) -> None:
    """Name over 200 and timezone over 64 chars are ValidationError."""
    fam = await make_family(dbsession)
    service = FamilyService(dbsession)
    with pytest.raises(ValidationError):
        await service.update(actor_for(fam.owner), "x" * 201, "UTC")
    with pytest.raises(ValidationError):
        await service.update(actor_for(fam.owner), "X", "a" * 65)

import pytest
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.permission_query import PermissionQuery
from app.db.sql.models.role_based import Permission
from app.db.sql.seed import ROLE_PERMISSIONS
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.errors import NotFoundError, PermissionDenied
from app.services.permissions import Perm
from app.services.permissions import Role as RoleCode
from tests.integration.family_factories import (
    actor_for,
    make_family,
    make_user,
    make_user_permission,
)

_ROLE_PERM_CASES = [
    (role, perm, perm.value in ROLE_PERMISSIONS[role])
    for role in RoleCode
    for perm in Perm
]


@pytest.mark.parametrize(("role", "perm", "allowed"), _ROLE_PERM_CASES)
async def test_require_matches_role_matrix(
    dbsession: AsyncSession, role: RoleCode, perm: Perm, allowed: bool
) -> None:
    """Every role passes exactly the permissions of the matrix."""
    fam = await make_family(dbsession)
    actor = actor_for(fam.by_role(role))
    access = AccessService(dbsession)
    if allowed:
        await access.require(actor, fam.family.id, perm)
    else:
        with pytest.raises(PermissionDenied):
            await access.require(actor, fam.family.id, perm)


async def test_system_actor_passes_any_family(dbsession: AsyncSession) -> None:
    """The system actor passes without family or permission."""
    fam = await make_family(dbsession)
    await AccessService(dbsession).require(
        Actor.system(), fam.family.id, Perm.FAMILY_MANAGE
    )


@pytest.mark.parametrize("role", list(RoleCode))
async def test_foreign_family_is_not_found(
    dbsession: AsyncSession, role: RoleCode
) -> None:
    """A foreign family id is NotFoundError for every role, even the owner."""
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    actor = actor_for(mine.by_role(role))
    with pytest.raises(NotFoundError) as info:
        await AccessService(dbsession).require(
            actor, other.family.id, Perm.PROGRESS_VIEW
        )
    assert str(other.family.id) not in info.value.message


async def test_actor_with_forged_family_is_not_found(
    dbsession: AsyncSession,
) -> None:
    """Actor.family_id must match the stored user family, not just the arg."""
    mine = await make_family(dbsession)
    other = await make_family(dbsession)
    forged = Actor(user_id=mine.owner.id, family_id=other.family.id, via="api")
    with pytest.raises(NotFoundError):
        await AccessService(dbsession).require(
            forged, other.family.id, Perm.FAMILY_MANAGE
        )


async def test_inactive_user_is_denied(dbsession: AsyncSession) -> None:
    """A deactivated user holds no permissions."""
    fam = await make_family(dbsession)
    fam.owner.is_active = False
    await dbsession.flush()
    with pytest.raises(PermissionDenied):
        await AccessService(dbsession).require(
            actor_for(fam.owner), fam.family.id, Perm.PROGRESS_VIEW
        )


async def test_direct_user_permission_is_honoured(
    dbsession: AsyncSession,
) -> None:
    """UserPermission rows still add permissions on top of the role."""
    fam = await make_family(dbsession)
    permission_id = (
        await dbsession.exec(
            select(Permission.id).where(Permission.name == Perm.WEEK_EDIT)
        )
    ).one()
    assert permission_id is not None
    dbsession.add(make_user_permission(fam.child.id, permission_id))
    await dbsession.flush()
    await AccessService(dbsession).require(
        actor_for(fam.child), fam.family.id, Perm.WEEK_EDIT
    )


async def test_effective_permissions_include_primary_role(
    dbsession: AsyncSession,
) -> None:
    """get_effective_permissions returns the User.role_id role's permissions."""
    fam = await make_family(dbsession)
    stranger = await make_user(dbsession, fam.family.id, RoleCode.CHILD)
    granted = await PermissionQuery(dbsession).get_effective_permissions(stranger.id)
    assert granted == set(ROLE_PERMISSIONS["child"])


async def test_require_member_matrix(dbsession: AsyncSession) -> None:
    """require_member: members and system pass; foreign/inactive do not."""
    fam = await make_family(dbsession)
    other = await make_family(dbsession)
    access = AccessService(dbsession)
    for role in RoleCode:
        await access.require_member(actor_for(fam.by_role(role)), fam.family.id)
    await access.require_member(Actor.system(), fam.family.id)
    with pytest.raises(NotFoundError):
        await access.require_member(actor_for(fam.owner), other.family.id)
    fam.child.is_active = False
    await dbsession.flush()
    with pytest.raises(PermissionDenied):
        await access.require_member(actor_for(fam.child), fam.family.id)

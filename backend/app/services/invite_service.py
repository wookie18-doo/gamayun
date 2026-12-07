import builtins
import hashlib
import hmac
import io
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Protocol

import segno
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.dal.family_query import FamilyQuery
from app.dal.invite_query import InviteQuery
from app.dal.user_query import UserQuery
from app.db.sql.models.family import Invite
from app.libs.telegram.links import build_start_link
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.dto.invite import InviteCreated, InviteDTO, InviteGrant
from app.services.dto.user import UserDTO
from app.services.errors import (
    ConflictError,
    NotFoundError,
    PermissionDenied,
    RateLimitedError,
    ValidationError,
)
from app.services.permissions import Perm, Role

_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_CODE_LENGTH = 8
_GROUP_LENGTH = 4
_ATTEMPTS_WINDOW_SECONDS = 3600
_HASH_ATTEMPTS = 5
_QR_SCALE = 8
_NORMALIZE_TABLE = str.maketrans({"O": "0", "I": "1", "L": "1"})
_INVITE_PERMS = {Role.PARENT: Perm.INVITE_PARENT, Role.CHILD: Perm.INVITE_CHILD}


class AttemptCounter(Protocol):
    """Counter with a lifetime, e.g. :class:`RedisService`."""

    async def incr_with_ttl(self, key: str, ttl_seconds: int) -> int:
        """
        Increment a counter, starting its expiry window on the first hit.

        :param key: counter key.
        :param ttl_seconds: counter lifetime.
        :return: the value after the increment.
        """
        ...


class InviteService:
    """
    Business logic for one-time invite codes.

    Builds its own :class:`~app.dal.invite_query.InviteQuery` from the
    session. Codes are stored only as ``HMAC-SHA256`` of the normalized
    code, keyed with ``settings.invite_secret``. Redemption attempts are
    counted in ``counter`` before any database lookup.
    """

    def __init__(self, session: AsyncSession, counter: AttemptCounter) -> None:
        if not settings.invite_secret:
            raise RuntimeError("INVITE_SECRET must be set to use invites")
        self.session = session
        self.queries = InviteQuery(session)
        self.family = FamilyQuery(session)
        self.users = UserQuery(session)
        self.access = AccessService(session)
        self.counter = counter
        self._secret = settings.invite_secret.encode()

    async def create(
        self, actor: Actor, role: Role, child_user_id: uuid.UUID | None = None
    ) -> InviteCreated:
        """
        Create an invite; ``invite:parent`` or ``invite:child`` is required.

        :param actor: who performs the action.
        :param role: role the invite grants: parent or child.
        :param child_user_id: for a child invite, the child to bind.
        :raises NotFoundError: if the actor has no family or the child is
            not in it.
        :raises ValidationError: if the role cannot be invited or the child
            argument does not fit the role.
        :return: the one-time code, its deep link and QR image.
        """
        if actor.family_id is None or actor.user_id is None:
            raise NotFoundError("family")
        if not settings.tg_bot_username:
            raise RuntimeError("TG_BOT_USERNAME must be set to build links")
        family_id = actor.family_id
        perm = _INVITE_PERMS.get(role)
        if perm is None:
            raise ValidationError("this role cannot be invited")
        await self.access.require(actor, family_id, perm)
        if role == Role.CHILD:
            await self._ensure_child(family_id, child_user_id)
        elif child_user_id is not None:
            raise ValidationError("child_user_id is only for child invites")
        code = await self._unique_code()
        await self.queries.create(
            family_id=family_id,
            role_id=await self.family.get_role_id(role),
            target_user_id=child_user_id,
            code_hash=self._hash(code),
            expires_at=datetime.now(UTC) + timedelta(hours=settings.invite_ttl_hours),
            created_by=actor.user_id,
        )
        deep_link = build_start_link(settings.tg_bot_username, f"inv_{code}")
        return InviteCreated(
            code=f"{code[:_GROUP_LENGTH]}-{code[_GROUP_LENGTH:]}",
            deep_link=deep_link,
            qr_png=self._qr_png(deep_link),
        )

    async def redeem_telegram(self, tg_user_id: int, code: str) -> UserDTO:
        """
        Bind a Telegram account to the child an invite was made for.

        Runs in the caller's transaction with the invite row locked. A
        child that already has a Telegram account is rebound to the new one.

        :param tg_user_id: Telegram user id of the redeemer.
        :param code: code as typed or taken from the deep link.
        :raises RateLimitedError: if the redeemer made too many attempts.
        :raises NotFoundError: if the code is unknown.
        :raises NotFoundError: if the code is unknown, expired, revoked, used,
            of another kind, or the child is inactive.
        :raises ConflictError: if the account is bound to another user.
        :return: the child the account is now bound to.
        """
        await self._rate_limit(f"tg:{tg_user_id}")
        invite = await self._lock_usable(code)
        child_role_id = await self.family.get_role_id(Role.CHILD)
        if invite.role_id != child_role_id or invite.target_user_id is None:
            raise NotFoundError("invite")
        child = await self.users.get_by_id(invite.target_user_id)
        if child is None or not child.is_active:
            raise NotFoundError("invite")
        owners = await self.users.retrieve(limit=1, telegram_id=tg_user_id)
        if owners and owners[0].id != child.id:
            raise ConflictError("telegram account is already bound")
        try:
            async with self.session.begin_nested():
                await self.users.update(child.id, telegram_id=tg_user_id)
        except IntegrityError as exc:
            raise ConflictError("telegram account is already bound") from exc
        await self.queries.mark_used(invite, child.id, datetime.now(UTC))
        return UserDTO(
            id=child.id,
            email=child.email,
            username=child.username,
            first_name=child.first_name,
            last_name=child.last_name,
            family_id=child.family_id,
            role=Role.CHILD.value,
            is_active=child.is_active,
            is_verified=child.is_verified,
        )

    async def redeem_registration(self, code: str, identifier: str) -> InviteGrant:
        """
        Validate a parent invite and keep its row locked until commit.

        The registration creates the user afterwards, so the invite is not
        consumed here: call :meth:`mark_used` with ``grant.invite_id`` in the
        same transaction once the user exists.

        The API layer must call ``mark_used`` in this transaction after
        creating the user.

        :param code: code as typed or taken from the link.
        :param identifier: rate limit key, e.g. the client IP.
        :raises RateLimitedError: if there were too many attempts.
        :raises NotFoundError: if the code is unknown.
        :raises NotFoundError: if the code is unknown, expired, revoked, used
            or of another kind.
        :return: family and role to register with, and the invite id.
        """
        await self._rate_limit(identifier)
        invite = await self._lock_usable(code)
        if invite.role_id != await self.family.get_role_id(Role.PARENT):
            raise NotFoundError("invite")
        return InviteGrant(
            family_id=invite.family_id, role_id=invite.role_id, invite_id=invite.id
        )

    async def mark_used(self, invite_id: uuid.UUID, user_id: uuid.UUID) -> None:
        """
        Consume an invite after the registration it granted.

        :param invite_id: ``InviteGrant.invite_id`` from the redemption.
        :param user_id: the user created by the registration.
        :raises NotFoundError: if the invite does not exist.
        :raises ConflictError: if it was consumed or revoked meanwhile.
        """
        invite = await self.queries.get_for_update(invite_id)
        if invite is None:
            raise NotFoundError("invite")
        if invite.used_at is not None or invite.revoked_at is not None:
            raise ConflictError("invite is no longer usable")
        await self.queries.mark_used(invite, user_id, datetime.now(UTC))

    async def revoke(self, actor: Actor, invite_id: uuid.UUID) -> None:
        """
        Revoke an unused invite of the actor's family.

        Needs the permission the invite's role needs to be created.

        :param actor: who performs the action.
        :param invite_id: invite to revoke.
        :raises NotFoundError: if the invite is not in the actor's family.
        :raises ConflictError: if the invite was already used.
        """
        if actor.family_id is None:
            raise NotFoundError("invite")
        invite = await self.queries.get_for_update(invite_id)
        if invite is None or invite.family_id != actor.family_id:
            raise NotFoundError("invite")
        parent_role_id = await self.family.get_role_id(Role.PARENT)
        perm = (
            Perm.INVITE_PARENT
            if invite.role_id == parent_role_id
            else Perm.INVITE_CHILD
        )
        await self.access.require(actor, invite.family_id, perm)
        if invite.used_at is not None:
            raise ConflictError("invite is already used")
        if invite.revoked_at is None:
            await self.queries.mark_revoked(invite, datetime.now(UTC))

    async def list(self, actor: Actor) -> builtins.list[InviteDTO]:
        """
        List the invites of the actor's family; requires ``invite:child``.

        :param actor: who performs the action.
        :raises NotFoundError: if the actor has no family.
        :return: invites, newest first, with who used them and when.
        """
        if actor.family_id is None:
            raise NotFoundError("family")
        await self.access.require(actor, actor.family_id, Perm.INVITE_CHILD)
        rows = await self.queries.list_with_roles(actor.family_id)
        return [
            InviteDTO(
                id=invite.id,
                role=role_name,
                target_user_id=invite.target_user_id,
                expires_at=invite.expires_at,
                used_at=invite.used_at,
                used_by=invite.used_by,
                revoked_at=invite.revoked_at,
                created_by=invite.created_by,
            )
            for invite, role_name in rows
        ]

    async def expire_stale(self, actor: Actor) -> int:
        """
        Delete invites that expired unused; system actor only.

        :param actor: must be the system actor.
        :raises PermissionDenied: if the actor is not the system.
        :return: number of deleted invites.
        """
        if not actor.is_system:
            raise PermissionDenied("system only")
        return await self.queries.delete_unused_expired(datetime.now(UTC))

    def _hash(self, normalized_code: str) -> str:
        return hmac.new(
            self._secret, normalized_code.encode(), hashlib.sha256
        ).hexdigest()

    async def _unique_code(self) -> str:
        for _ in range(_HASH_ATTEMPTS):
            code = "".join(secrets.choice(_ALPHABET) for _ in range(_CODE_LENGTH))
            if not await self.queries.hash_exists(self._hash(code)):
                return code
        raise RuntimeError("could not generate a unique invite code")

    @staticmethod
    def _qr_png(link: str) -> bytes:
        buffer = io.BytesIO()
        segno.make(link).save(buffer, kind="png", scale=_QR_SCALE)
        return buffer.getvalue()

    async def _ensure_child(
        self, family_id: uuid.UUID, child_user_id: uuid.UUID | None
    ) -> None:
        if child_user_id is None:
            raise ValidationError("child_user_id is required for child invites")
        member = await self.family.get_user_with_role(family_id, child_user_id)
        if member is None:
            raise NotFoundError("user")
        if member[1] != Role.CHILD:
            raise ValidationError("target user is not a child")

    async def _rate_limit(self, identifier: str) -> None:
        attempts = await self.counter.incr_with_ttl(
            f"invite:attempts:{identifier}", _ATTEMPTS_WINDOW_SECONDS
        )
        if attempts > settings.invite_max_attempts_per_hour:
            raise RateLimitedError("too many invite attempts, try later")

    async def _lock_usable(self, code: str) -> Invite:
        normalized = normalize_code(code)
        invalid = len(normalized) != _CODE_LENGTH or any(
            char not in _ALPHABET for char in normalized
        )
        invite = (
            None
            if invalid
            else await self.queries.get_by_hash_for_update(self._hash(normalized))
        )
        if invite is None:
            raise NotFoundError("invite")
        unusable = (
            invite.revoked_at is not None
            or invite.used_at is not None
            or invite.expires_at <= datetime.now(UTC)
        )
        if unusable:
            raise NotFoundError("invite")
        return invite


def normalize_code(code: str) -> str:
    """
    Bring a user-typed code to its canonical form.

    :param code: raw code, possibly lowercase, dashed or with look-alikes.
    :return: uppercase code without dashes and spaces; O->0, I/L->1.
    """
    cleaned = code.upper().replace("-", "").replace(" ", "")
    return cleaned.translate(_NORMALIZE_TABLE)

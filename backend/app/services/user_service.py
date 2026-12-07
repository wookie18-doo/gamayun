import re
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.dal.user_query import UserQuery
from app.db.sql.models.enums import Grade, Language
from app.db.sql.models.users import User
from app.libs.language.translit import slugify, slugify_username
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.auth_service import (
    InvalidTokenError,
    create_token,
    decode_token,
    generate_otp_code,
    hash_secret,
    verify_secret,
)
from app.services.dto.invite import InviteGrant
from app.services.dto.user import ProfileDTO, ProfileUpdate, UserDTO
from app.services.email_sender import EmailReason, EmailSender, is_child_address
from app.services.errors import (
    ConflictError,
    NotFoundError,
    PermissionDenied,
    ValidationError,
)
from app.services.permissions import Perm, Role

_USERNAME_ATTEMPTS = 5
_NAME_MAX = 150
FAMILY_NAME_MAX = 200
_EMAIL_LOCAL_NAME_MAX = 64
_PHONE_MAX = 32
_TIMEZONE_MAX = 64
_USERNAME_RE = re.compile(r"^[a-z0-9_]{3,150}$")
_NOT_NULL_FIELDS = (
    "username",
    "first_name",
    "last_name",
    "timezone",
    "locale",
    "notify_submissions",
    "notify_weekly",
)


class InvalidCredentialsError(Exception):
    """Raised when an email/password pair doesn't match a user."""


class InvalidOtpError(Exception):
    """Raised when an OTP code is missing, expired, or doesn't match."""


class UserService:
    """
    Business logic for registration, authentication, and account recovery.

    Builds its own :class:`~app.dal.user_query.UserQuery` from the db
    session/connection it's given -- callers never construct a query object
    themselves. Also depends on
    :class:`~app.services.email_sender.EmailSender` for delivering
    verification/reset/OTP emails. Neither hashing nor JWT handling happens
    here directly -- that's :mod:`app.services.auth_service`.
    """

    def __init__(self, session: AsyncSession, email_sender: EmailSender) -> None:
        self.session = session
        self.dao = UserQuery(session)
        self.access = AccessService(session)
        self.email_sender = email_sender

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        """
        Fetch a user by primary key, e.g. to resolve a request's access token.

        :param user_id: user id.
        :return: the user, or ``None`` if it doesn't exist.
        """
        return await self.dao.get_by_id(user_id)

    async def register(
        self,
        email: str,
        password: str,
        *,
        username: str | None = None,
        first_name: str,
        last_name: str,
        phone: str | None = None,
        grant: InviteGrant | None = None,
    ) -> User:
        """
        Create a new user and kick off email verification.

        Without ``grant`` a new family is created and the user becomes its
        owner in the same transaction; with it the user joins the granted
        family with the granted role. A missing ``username`` is derived from
        the name, with ``_2``, ``_3``... on collisions.

        :param email: user email.
        :param password: plaintext password to hash and store.
        :param username: user handle; generated from the name if omitted.
        :param first_name: user first name.
        :param last_name: user last name.
        :param phone: user phone number.
        :param grant: family and role taken from a redeemed invite.
        :raises ValidationError: if the email is in the child email domain.
        :raises ConflictError: if the email, phone or username is taken.
        :return: the created user.
        """
        if is_child_address(email):
            raise ValidationError("this email domain is reserved")
        if phone is not None and await self.dao.retrieve(limit=1, phone=phone):
            raise ConflictError("phone is already taken")
        hashed_password = hash_secret(password)

        async def make(name: str) -> User:
            if grant is None:
                family = await self.dao.create_family(
                    f"{first_name} {last_name}".strip()[:FAMILY_NAME_MAX]
                )
                family_id = family.id
                role_id = await self.dao.get_role_id(Role.OWNER)
            else:
                family_id, role_id = grant.family_id, grant.role_id
            return await self.dao.create(
                id=uuid.uuid4(),
                email=email,
                hashed_password=hashed_password,
                is_active=True,
                is_superuser=False,
                is_verified=False,
                phone=phone,
                username=name,
                first_name=first_name,
                last_name=last_name,
                family_id=family_id,
                role_id=role_id,
            )

        user = await self._insert_with_username(
            email, username, slugify_username(first_name, last_name), make
        )
        token = create_token(
            user.id, "verify", settings.users_verification_token_lifetime_seconds
        )
        await self.email_sender.send(
            EmailReason.VERIFY_EMAIL, user.email, {"token": token}
        )
        return user

    async def authenticate(self, email: str, password: str) -> User:
        """
        Check credentials and return the matching active user.

        :param email: claimed email.
        :param password: claimed plaintext password.
        :raises InvalidCredentialsError: if the credentials don't match an
            active user.
        :return: the authenticated user.
        """
        user = await self.dao.get_by_email(email)
        if user is None or not verify_secret(password, user.hashed_password):
            raise InvalidCredentialsError
        if not user.is_active:
            raise InvalidCredentialsError
        return user

    def issue_access_token(self, user: User) -> str:
        """
        Issue an access token for an already-authenticated user.

        :param user: the user to issue a token for.
        :return: encoded access token.
        """
        return create_token(
            user.id, "access", settings.users_access_token_lifetime_seconds
        )

    def issue_refresh_token(self, user: User) -> str:
        """
        Issue a refresh token for an already-authenticated user.

        Long-lived counterpart to :meth:`issue_access_token`, redeemable via
        :meth:`refresh_access_token` for a new access token without asking
        the user to log in again.

        :param user: the user to issue a token for.
        :return: encoded refresh token.
        """
        return create_token(
            user.id, "refresh", settings.users_refresh_token_lifetime_seconds
        )

    async def refresh_access_token(self, refresh_token: str) -> User:
        """
        Verify a refresh token and return the user to issue a new access token for.

        Doesn't rotate or revoke the refresh token -- like the rest of this
        service's tokens, it stays valid (and replayable) until it expires
        on its own.

        :param refresh_token: refresh token issued by :meth:`issue_refresh_token`.
        :raises app.services.auth_service.InvalidTokenError: if the token is
            invalid, expired, or the user no longer exists or is inactive.
        :return: the user the refresh token belongs to.
        """
        user_id = decode_token(refresh_token, expected_type="refresh")
        user = await self.dao.get_by_id(user_id)
        if user is None or not user.is_active:
            raise InvalidTokenError
        return user

    async def request_password_reset(self, email: str) -> None:
        """
        Send a password-reset token, if ``email`` belongs to a user.

        Silently does nothing for unknown emails, so callers can't use this
        to enumerate registered accounts.

        :param email: email to send the reset token to.
        """
        user = await self.dao.get_by_email(email)
        if user is None:
            return
        token = create_token(
            user.id, "reset", settings.users_reset_password_token_lifetime_seconds
        )
        await self.email_sender.send(
            EmailReason.RESET_PASSWORD, user.email, {"token": token}
        )

    async def reset_password(self, token: str, new_password: str) -> None:
        """
        Consume a password-reset token and set a new password.

        :param token: reset token issued by :meth:`request_password_reset`.
        :param new_password: new plaintext password to hash and store.
        :raises app.services.auth_service.InvalidTokenError: if the token is
            invalid, expired, or the user no longer exists.
        """
        user_id = decode_token(token, expected_type="reset")
        user = await self.dao.get_by_id(user_id)
        if user is None:
            raise InvalidTokenError
        await self.dao.update_password(user, hash_secret(new_password))

    async def verify_email(self, token: str) -> None:
        """
        Consume an email-verification token.

        :param token: verification token issued during :meth:`register`.
        :raises app.services.auth_service.InvalidTokenError: if the token is
            invalid, expired, or the user no longer exists.
        """
        user_id = decode_token(token, expected_type="verify")
        user = await self.dao.get_by_id(user_id)
        if user is None:
            raise InvalidTokenError
        await self.dao.mark_verified(user)

    async def send_otp(self, email: str) -> None:
        """
        Generate and send a one-time-password, if ``email`` belongs to a user.

        Silently does nothing for unknown emails, so callers can't use this
        to enumerate registered accounts.

        :param email: email to send the OTP to.
        """
        user = await self.dao.get_by_email(email)
        if user is None:
            return
        code = generate_otp_code()
        expires_at = datetime.now(UTC) + timedelta(
            seconds=settings.users_otp_lifetime_seconds
        )
        await self.dao.set_otp(user, hash_secret(code), expires_at)
        await self.email_sender.send(EmailReason.OTP, user.email, {"code": code})

    async def verify_otp(self, email: str, code: str) -> User:
        """
        Consume a pending OTP code and return the matching user.

        :param email: email the OTP was requested for.
        :param code: OTP code to check.
        :raises InvalidOtpError: if there's no pending OTP, it expired, or
            ``code`` doesn't match.
        :return: the user the OTP belongs to.
        """
        user = await self.dao.get_by_email(email)
        if user is None:
            raise InvalidOtpError

        pending = await self.dao.get_otp(user)
        if pending is None:
            raise InvalidOtpError
        otp_hash, expires_at = pending
        if expires_at.tzinfo is None:
            # Some DB drivers (e.g. SQLite) drop tzinfo on round-trip; the
            # value was always stored as UTC, so treat a naive read as UTC.
            expires_at = expires_at.replace(tzinfo=UTC)
        if datetime.now(UTC) > expires_at or not verify_secret(code, otp_hash):
            raise InvalidOtpError

        await self.dao.clear_otp(user)
        return user

    async def create_child(
        self, actor: Actor, first_name: str, last_name: str, grade: Grade
    ) -> UserDTO:
        """
        Create a child in the actor's family; requires ``child:manage``.

        The child gets a synthetic email in the child email domain and a
        random password that is never stored or shown anywhere: children log
        in through Telegram only. No verification email is sent.

        :param actor: who performs the action.
        :param first_name: child first name.
        :param last_name: child last name.
        :param grade: school grade.
        :raises NotFoundError: if the actor has no family.
        :raises ValidationError: if a name is blank or too long.
        :return: the created child.
        """
        if actor.family_id is None:
            raise NotFoundError("family")
        family_id = actor.family_id
        await self.access.require(actor, family_id, Perm.CHILD_MANAGE)
        first_name, last_name = first_name.strip(), last_name.strip()
        if not first_name or not last_name:
            raise ValidationError("child name must not be empty")
        if len(first_name) > _NAME_MAX or len(last_name) > _NAME_MAX:
            raise ValidationError("child name is too long")
        user_id = uuid.uuid4()
        email = (
            f"{slugify(first_name)[:_EMAIL_LOCAL_NAME_MAX] or 'child'}_{user_id.hex}"
            f"@{settings.child_email_domain}"
        )
        hashed_password = hash_secret(uuid.uuid4().hex)
        role_id = await self.dao.get_role_id(Role.CHILD)

        async def make(name: str) -> User:
            child = await self.dao.create(
                id=user_id,
                email=email,
                hashed_password=hashed_password,
                is_active=True,
                is_superuser=False,
                is_verified=True,
                username=name,
                first_name=first_name,
                last_name=last_name,
                family_id=family_id,
                role_id=role_id,
            )
            await self.dao.create_child_profile(child.id, grade)
            return child

        child = await self._insert_with_username(
            email, None, slugify_username(first_name, last_name), make
        )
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

    async def _insert_with_username(
        self,
        email: str,
        explicit: str | None,
        base: str,
        make: Callable[[str], Awaitable[User]],
    ) -> User:
        # Savepoint per attempt keeps the outer transaction usable after a race.
        for _ in range(_USERNAME_ATTEMPTS):
            if explicit is not None:
                username = explicit
            else:
                taken = await self.dao.taken_usernames(base)
                username = self._free_username(base, taken)
            try:
                async with self.session.begin_nested():
                    return await make(username)
            except IntegrityError as exc:
                if explicit is not None or await self.dao.get_by_email(email):
                    raise ConflictError(
                        "email, username or phone is already taken"
                    ) from exc
        raise ConflictError("could not allocate a unique username")

    @staticmethod
    def _free_username(base: str, taken: set[str]) -> str:
        if base not in taken:
            return base
        suffix = 2
        while f"{base}_{suffix}" in taken:
            suffix += 1
        return f"{base}_{suffix}"

    async def get_profile(self, actor: Actor) -> ProfileDTO:
        """
        Return the actor's own account.

        :param actor: who performs the action.
        :raises NotFoundError: if the actor is not a known user.
        :return: the account with personal settings.
        """
        user = await self._current(actor)
        return await self._profile(user)

    async def update_profile(self, actor: Actor, changes: ProfileUpdate) -> ProfileDTO:
        """
        Change the actor's own names, phone, username and settings.

        Only fields that were set on ``changes`` apply; ``phone`` may be set
        to ``None`` to clear it.

        :param actor: who performs the action.
        :param changes: new values.
        :raises NotFoundError: if the actor is not a known user.
        :raises ValidationError: if a value is null (except phone) or invalid.
        :raises ConflictError: if the username or phone is taken.
        :return: the updated account.
        """
        user = await self._current(actor)
        values = changes.model_dump(exclude_unset=True)
        self._validate_profile(values)
        if values:
            try:
                async with self.session.begin_nested():
                    await self.dao.update(user.id, **values)
            except IntegrityError as exc:
                raise ConflictError("username or phone is already taken") from exc
        return await self._profile(user)

    async def login_telegram(self, telegram_id: int) -> User:
        """
        Return the active panel user bound to a verified Telegram account.

        :param telegram_id: Telegram user id from a verified login payload.
        :raises InvalidCredentialsError: if no active user is bound to it.
        :raises PermissionDenied: if the user is a child; children use the
            bot only.
        :return: the user to start a session for.
        """
        user = await self.dao.get_by_telegram_id(telegram_id)
        if user is None or not user.is_active:
            raise InvalidCredentialsError
        if await self.dao.get_role_name(user.role_id) == Role.CHILD:
            raise PermissionDenied("children cannot use the panel")
        return user

    async def _current(self, actor: Actor) -> User:
        if actor.user_id is None:
            raise NotFoundError("user")
        user = await self.dao.get_by_id(actor.user_id)
        if user is None:
            raise NotFoundError("user")
        return user

    async def _profile(self, user: User) -> ProfileDTO:
        return ProfileDTO(
            id=user.id,
            email=user.email,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
            phone=user.phone,
            family_id=user.family_id,
            role=await self.dao.get_role_name(user.role_id),
            is_verified=user.is_verified,
            telegram_id=user.telegram_id,
            timezone=user.timezone,
            locale=user.locale,
            notify_submissions=user.notify_submissions,
            notify_weekly=user.notify_weekly,
        )

    @staticmethod
    def _validate_profile(values: dict[str, Any]) -> None:
        nulls = [
            name for name in _NOT_NULL_FIELDS if name in values and values[name] is None
        ]
        if nulls:
            raise ValidationError(f"{', '.join(nulls)} must not be null")
        for name in ("first_name", "last_name"):
            if name in values:
                values[name] = values[name].strip()
                if not values[name] or len(values[name]) > _NAME_MAX:
                    raise ValidationError(f"{name} must be 1..{_NAME_MAX} characters")
        username = values.get("username")
        if username is not None and not _USERNAME_RE.match(username):
            raise ValidationError("username must be 3..150 of a-z, 0-9, _")
        phone = values.get("phone")
        if phone is not None and not 0 < len(phone) <= _PHONE_MAX:
            raise ValidationError(f"phone must be 1..{_PHONE_MAX} characters")
        locale = values.get("locale")
        if locale is not None and locale not in {item.value for item in Language}:
            raise ValidationError("unsupported locale")
        timezone = values.get("timezone")
        if timezone is not None:
            UserService._check_timezone(timezone)

    @staticmethod
    def _check_timezone(timezone: str) -> None:
        try:
            if len(timezone) > _TIMEZONE_MAX:
                raise ValueError(timezone)
            ZoneInfo(timezone)
        except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
            raise ValidationError(f"unknown timezone {timezone}") from exc

    async def get_actor_by_telegram_id(self, telegram_id: int) -> Actor | None:
        """
        Resolve the bot actor of a Telegram account.

        :param telegram_id: Telegram user id of the update sender.
        :return: actor, or ``None`` if no active user is bound to the account.
        """
        user = await self.dao.get_by_telegram_id(telegram_id)
        if user is None or not user.is_active:
            return None
        return Actor(user_id=user.id, family_id=user.family_id, via="bot")

    async def role_of(self, user_id: uuid.UUID) -> str | None:
        """
        Find the primary role code of a user.

        :param user_id: user id.
        :return: ``owner``, ``parent`` or ``child``; ``None`` if the user is gone.
        """
        user = await self.dao.get_by_id(user_id)
        if user is None:
            return None
        return await self.dao.get_role_name(user.role_id)

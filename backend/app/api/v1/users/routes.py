from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.api.base.base import RequestUser
from app.api.dependencies.auth import require_auth
from app.api.dependencies.invites import Registrar, get_registrar
from app.api.dependencies.users import get_user_service
from app.api.v1.users.schema import (
    ForgotPasswordRequest,
    LoginRequest,
    RefreshTokenRequest,
    RequestOtpRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserCreate,
    UserRead,
    VerifyEmailRequest,
    VerifyOtpRequest,
)
from app.db.sql.models.users import User
from app.services.auth_service import InvalidTokenError
from app.services.user_service import (
    InvalidCredentialsError,
    InvalidOtpError,
    UserService,
)

router = APIRouter()


def _issue_session(
    user: User, response: Response, user_service: UserService
) -> TokenResponse | None:
    """
    Issue an access+refresh token pair for ``user``.

    Shared by :func:`login` and :func:`verify_otp` -- both end the same way,
    once a user has been confirmed by whatever means.

    :param user: the user to start a session for.
    :param response: current response, used to set the auth cookies.
    :param user_service: user service.
    :return: the issued tokens.
    """
    token = user_service.issue_access_token(user)
    refresh_token = user_service.issue_refresh_token(user)
    return TokenResponse(access_token=token, refresh_token=refresh_token)


@router.post(
    "/users/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    tags=["users"],
)
async def register(
    user_create: UserCreate,
    request: Request,
    registrar: Registrar = Depends(get_registrar),
) -> User:
    """
    Register a user, with an invite code or as the owner of a new family.

    :param user_create: registration payload.
    :param request: current request, used for the client address.
    :param registrar: registration flow.
    :return: the newly created user.
    """
    return await registrar.register(
        email=user_create.email,
        password=user_create.password,
        username=user_create.username,
        first_name=user_create.first_name,
        last_name=user_create.last_name,
        phone=user_create.phone,
        invite_code=user_create.invite_code,
        client_ip=request.client.host if request.client else "unknown",
    )


@router.post("/auth/login", tags=["auth"])
async def login(
    credentials: LoginRequest,
    response: Response,
    user_service: UserService = Depends(get_user_service),
) -> TokenResponse | None:
    """
    Authenticate a user and issue an access token.

    :param credentials: email/password payload.
    :param response: current response, used to set the auth cookie.
    :param user_service: user service.
    :raises HTTPException: 401, if the credentials are invalid.
    :return: see :func:`_issue_session`.
    """
    try:
        user = await user_service.authenticate(credentials.email, credentials.password)
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        ) from exc

    return _issue_session(user, response, user_service)


@router.post("/auth/refresh", tags=["auth"])
async def refresh_token(
    response: Response,
    payload: RefreshTokenRequest | None = None,
    user_service: UserService = Depends(get_user_service),
) -> TokenResponse | None:
    """
    Exchange a refresh token for a new access token.

    Reads the refresh token from the request body.
    Doesn't rotate the refresh token -- it keeps working until it expires on
    its own, same as the tokens :func:`_issue_session` hands out.

    :param response: current response, used to set the new session cookie.
    :param payload: refresh token issued at login, if not sent as a cookie.
    :param user_service: user service.
    :raises HTTPException: 401, if the refresh token is missing, invalid,
        expired, or the account is no longer active.
    :return: a fresh access token, paired with the
        same refresh token.
    """
    refresh_token_value = payload.refresh_token if payload is not None else None
    if refresh_token_value is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing refresh token",
        )

    try:
        user = await user_service.refresh_access_token(refresh_token_value)
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        ) from exc

    token = user_service.issue_access_token(user)
    return TokenResponse(access_token=token, refresh_token=refresh_token_value)


@router.post(
    "/auth/forgot-password", status_code=status.HTTP_202_ACCEPTED, tags=["auth"]
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    user_service: UserService = Depends(get_user_service),
) -> None:
    """
    Request a password reset email.

    Always responds 202, whether or not the email is registered, so callers
    can't use this endpoint to enumerate accounts.

    :param payload: email to send the reset link to.
    :param user_service: user service.
    """
    await user_service.request_password_reset(payload.email)


@router.post(
    "/auth/reset-password", status_code=status.HTTP_204_NO_CONTENT, tags=["auth"]
)
async def reset_password(
    payload: ResetPasswordRequest,
    user_service: UserService = Depends(get_user_service),
) -> None:
    """
    Consume a password-reset token and set a new password.

    :param payload: reset token and new password.
    :param user_service: user service.
    :raises HTTPException: 400, if the token is invalid or expired.
    """
    try:
        await user_service.reset_password(payload.token, payload.new_password)
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired token",
        ) from exc


@router.post("/auth/verify", status_code=status.HTTP_204_NO_CONTENT, tags=["auth"])
async def verify_email(
    payload: VerifyEmailRequest,
    user_service: UserService = Depends(get_user_service),
) -> None:
    """
    Consume an email-verification token.

    :param payload: verification token.
    :param user_service: user service.
    :raises HTTPException: 400, if the token is invalid or expired.
    """
    try:
        await user_service.verify_email(payload.token)
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired token",
        ) from exc


@router.post("/auth/otp/request", status_code=status.HTTP_202_ACCEPTED, tags=["auth"])
async def request_otp(
    payload: RequestOtpRequest,
    user_service: UserService = Depends(get_user_service),
) -> None:
    """
    Send a one-time-password for passwordless login.

    Always responds 202, whether or not the email is registered, so callers
    can't use this endpoint to enumerate accounts.

    :param payload: email to send the OTP to.
    :param user_service: user service.
    """
    await user_service.send_otp(payload.email)


@router.post("/auth/otp/verify", tags=["auth"])
async def verify_otp(
    payload: VerifyOtpRequest,
    response: Response,
    user_service: UserService = Depends(get_user_service),
) -> TokenResponse | None:
    """
    Consume an OTP code and issue an access token, like :func:`login`.

    :param payload: email and OTP code.
    :param response: current response, used to set the auth cookie.
    :param user_service: user service.
    :raises HTTPException: 401, if the OTP is missing, expired, or wrong.
    :return: see :func:`_issue_session`.
    """
    try:
        user = await user_service.verify_otp(payload.email, payload.code)
    except InvalidOtpError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired OTP",
        ) from exc

    return _issue_session(user, response, user_service)


@router.get("/users/me", response_model=UserRead, tags=["users"])
async def read_current_user(user: RequestUser = Depends(require_auth)) -> User:
    """
    Return the currently authenticated user.

    :param user: the authenticated user proxy.
    :return: the user.
    """
    # require_auth already guarantees unwrap() isn't None here.
    return cast(User, user.unwrap())

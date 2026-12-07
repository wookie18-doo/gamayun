from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies.users import get_user_service
from app.api.v1.auth.schema import TelegramLoginRequest
from app.api.v1.users.schema import TokenResponse
from app.config.settings import settings
from app.libs.telegram.login import verify_telegram_login
from app.services.user_service import InvalidCredentialsError, UserService

router = APIRouter()


@router.post("/auth/telegram", tags=["auth"])
async def telegram_login(
    payload: TelegramLoginRequest,
    user_service: UserService = Depends(get_user_service),
) -> TokenResponse:
    """
    Log in with the Telegram Login Widget and issue the usual token pair.

    :param payload: signed widget payload.
    :param user_service: user service.
    :raises HTTPException: 401, if the signature is bad or stale, or no
        active user is bound to the Telegram account.
    :return: access and refresh tokens.
    """
    if not verify_telegram_login(payload.to_check_data(), settings.tg_bot_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Telegram login",
        )
    try:
        user = await user_service.login_telegram(payload.id)
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Telegram login",
        ) from exc
    return TokenResponse(
        access_token=user_service.issue_access_token(user),
        refresh_token=user_service.issue_refresh_token(user),
    )

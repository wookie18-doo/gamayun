import uuid

from pydantic import BaseModel, ConfigDict, EmailStr


class UserRead(BaseModel):
    """Represents a user returned from the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    is_active: bool
    is_superuser: bool
    is_verified: bool
    phone: str | None = None
    username: str
    first_name: str
    last_name: str
    family_id: uuid.UUID
    role_id: int
    telegram_id: int | None = None


class UserCreate(BaseModel):
    """Represents a registration payload."""

    email: EmailStr
    password: str
    username: str | None = None
    first_name: str
    last_name: str
    phone: str | None = None
    invite_code: str | None = None


class LoginRequest(BaseModel):
    """Represents a login payload."""

    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    """Represents an issued access token."""

    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"  # noqa: S105


class RefreshTokenRequest(BaseModel):
    """Represents a refresh-token exchange payload."""

    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    """Represents a password-reset request payload."""

    email: EmailStr


class ResetPasswordRequest(BaseModel):
    """Represents a password-reset confirmation payload."""

    token: str
    new_password: str


class VerifyEmailRequest(BaseModel):
    """Represents an email-verification payload."""

    token: str


class RequestOtpRequest(BaseModel):
    """Represents a one-time-password request payload."""

    email: EmailStr


class VerifyOtpRequest(BaseModel):
    """Represents a one-time-password confirmation payload."""

    email: EmailStr
    code: str

import uuid

from app.db.sql.models.users import User
from app.services.auth_service import create_token

API = "/api/v1"
_TOKEN_LIFETIME = 600


def bearer(user: User) -> dict[str, str]:
    """
    Build an Authorization header with an access token for a user.

    :param user: the user to authenticate as.
    :return: request headers.
    """
    token = create_token(user.id, "access", _TOKEN_LIFETIME)
    return {"Authorization": f"Bearer {token}"}


def unique_email() -> str:
    """
    Build an email no other test uses.

    :return: a fresh address.
    """
    return f"{uuid.uuid4().hex}@example.com"

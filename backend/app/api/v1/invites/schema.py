import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.services.permissions import Role


class InviteCreate(BaseModel):
    """Represents an invite creation payload."""

    role: Role
    child_user_id: uuid.UUID | None = None


class InviteCreatedRead(BaseModel):
    """Represents a new invite; the only time its code is visible."""

    code: str
    deep_link: str
    qr_png_base64: str


class InviteRead(BaseModel):
    """Represents a listed invite; never carries the code."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    target_user_id: uuid.UUID | None
    expires_at: datetime
    used_at: datetime | None
    used_by: uuid.UUID | None
    revoked_at: datetime | None
    created_by: uuid.UUID

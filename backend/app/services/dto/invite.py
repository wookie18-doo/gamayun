import uuid
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


@dataclass(frozen=True)
class InviteGrant:
    """Family and role an invite lets a registering user join with."""

    family_id: UUID
    role_id: int
    invite_id: UUID | None = None


@dataclass(frozen=True)
class InviteCreated:
    """A freshly created invite; the only moment the code is visible."""

    code: str
    deep_link: str
    qr_png: bytes


class InviteDTO(BaseModel):
    """Invite as listed to family members; never carries the code."""

    id: uuid.UUID
    role: str
    target_user_id: uuid.UUID | None
    expires_at: datetime
    used_at: datetime | None
    used_by: uuid.UUID | None
    revoked_at: datetime | None
    created_by: uuid.UUID

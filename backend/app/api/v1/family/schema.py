import uuid

from pydantic import BaseModel, ConfigDict

from app.services.dto.child import ChildProfileSummary
from app.services.permissions import Role


class FamilyRead(BaseModel):
    """Represents the current family."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    timezone: str


class FamilyUpdate(BaseModel):
    """Represents a partial update of the family."""

    name: str | None = None
    timezone: str | None = None


class FamilyUserRead(BaseModel):
    """Represents a family member."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    username: str
    first_name: str
    last_name: str
    role: str
    is_active: bool
    telegram_linked: bool
    profile: ChildProfileSummary | None


class FamilyUserUpdate(BaseModel):
    """Represents a partial update of a family member."""

    role: Role | None = None
    is_active: bool | None = None


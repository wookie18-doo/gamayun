import uuid

from pydantic import BaseModel, ConfigDict

from app.services.dto.child import ChildProfileSummary


class FamilyDTO(BaseModel):
    """Family as seen by services' callers."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    timezone: str


class FamilyUserDTO(BaseModel):
    """Family member with the code of their primary role."""

    id: uuid.UUID
    email: str
    username: str
    first_name: str
    last_name: str
    role: str
    is_active: bool
    telegram_linked: bool = False
    profile: ChildProfileSummary | None = None

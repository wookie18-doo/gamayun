import uuid

from pydantic import BaseModel, Field

from app.services.subjects.base import ExtractedAnswer


class VisionTaskResult(ExtractedAnswer):
    """What the vision model read for one task."""

    assignment_id: uuid.UUID


class VisionCheckResponse(BaseModel):
    """Structured answer of the vision call over all photos of a submission."""

    results: list[VisionTaskResult] = Field(default_factory=list)

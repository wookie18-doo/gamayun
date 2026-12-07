import uuid
from decimal import Decimal

import sqlalchemy as sa
from sqlmodel import Field

from app.db.sql.base import Base


class LlmCall(Base, table=True):
    """Cost and latency record of one LLM call."""

    __tablename__ = "llm_call"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    purpose: str = Field(max_length=100)
    model: str = Field(max_length=100)
    tokens_in: int = Field(default=0)
    tokens_out: int = Field(default=0)
    cost: Decimal = Field(
        default=Decimal(0),
        sa_column=sa.Column(sa.Numeric(12, 6), nullable=False),
    )
    latency_ms: int = Field(default=0)
    family_id: uuid.UUID | None = Field(
        default=None, foreign_key="family.id", index=True, ondelete="SET NULL"
    )
    ref_id: uuid.UUID | None = Field(default=None)

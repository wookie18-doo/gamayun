import uuid

import sqlalchemy as sa
from sqlmodel import Field

from app.db.sql.base import Base


class SkillLevel(Base, table=True):
    """A child's current level and attempt counters on a topic."""

    __tablename__ = "skill_level"
    __table_args__ = (sa.UniqueConstraint("child_id", "topic_id"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    child_id: uuid.UUID = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    topic_id: int = Field(foreign_key="topic.id")
    level: int = Field(default=1, sa_column_kwargs={"server_default": "1"})
    attempts: int = Field(default=0, sa_column_kwargs={"server_default": "0"})
    correct: int = Field(default=0, sa_column_kwargs={"server_default": "0"})

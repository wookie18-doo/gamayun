import uuid

import sqlalchemy as sa
from sqlmodel import Field

from app.db.sql.base import Base
from app.db.sql.models.enums import Language, pg_enum


class LexiconForm(Base, table=True):
    """A word form of a language with its lemma, loaded from a dictionary."""

    __tablename__ = "lexicon_form"
    __table_args__ = (
        sa.Index("ix_lexicon_form_language_form", "language", "form"),
        sa.Index("ix_lexicon_form_language_lemma", "language", "lemma"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    language: Language = Field(
        sa_column=sa.Column(pg_enum(Language, "language"), nullable=False)
    )
    form: str = Field(max_length=100)
    lemma: str = Field(max_length=100)
    pos: str | None = Field(default=None, max_length=20)

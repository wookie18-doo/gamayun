from app.dal.sql.base_query import BaseQuery
from app.db.sql.models.llm import LlmCall


class LlmCallDAO(BaseQuery[LlmCall]):
    """SQL queries for LLM call records, via SQLModel."""

    _model = LlmCall

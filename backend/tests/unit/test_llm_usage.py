from decimal import Decimal
from typing import Any, cast
from uuid import uuid4

from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.sql.models.llm import LlmCall
from app.libs.llm.protocol import LlmUsage
from app.services.llm_usage import record_usage


class _Session:
    def __init__(self, fail: bool = False) -> None:
        self.added: list[LlmCall] = []
        self.committed = False
        self.fail = fail

    def add(self, row: LlmCall) -> None:
        self.added.append(row)

    async def flush(self) -> None:
        if self.fail:
            raise RuntimeError("db down")

    async def commit(self) -> None:
        self.committed = True


class _Factory:
    def __init__(self, session: _Session) -> None:
        self.session = session

    def __call__(self) -> _Factory:
        return self

    async def __aenter__(self) -> _Session:
        return self.session

    async def __aexit__(self, *exc_info: object) -> None:
        return None


def _factory(session: _Session) -> async_sessionmaker[AsyncSession]:
    return cast(Any, _Factory(session))


def _usage(cost: float | None) -> LlmUsage:
    return LlmUsage(
        purpose="content.import_page",
        model="m",
        tokens_in=10,
        tokens_out=5,
        cost=cost,
        latency_ms=123,
        family_id=uuid4(),
        ref_id=uuid4(),
    )


async def test_record_usage_writes_a_row_and_commits() -> None:
    """The callback stores one LlmCall with the reported numbers."""
    session = _Session()
    usage = _usage(0.0125)

    await record_usage(_factory(session), usage)

    [row] = session.added
    assert (row.purpose, row.model) == ("content.import_page", "m")
    assert (row.tokens_in, row.tokens_out, row.latency_ms) == (10, 5, 123)
    assert row.cost == Decimal("0.0125")
    assert (row.family_id, row.ref_id) == (usage.family_id, usage.ref_id)
    assert session.committed


async def test_unknown_cost_is_stored_as_zero() -> None:
    """A call without a price is recorded with cost 0."""
    session = _Session()

    await record_usage(_factory(session), _usage(None))

    assert session.added[0].cost == Decimal(0)


async def test_record_usage_never_raises() -> None:
    """A failing database does not break the LLM call."""
    session = _Session(fail=True)

    await record_usage(_factory(session), _usage(1.0))

    assert not session.committed

from decimal import Decimal

from loguru import logger
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.sql.llm_call_dao import LlmCallDAO
from app.libs.llm.protocol import LlmUsage


async def record_usage(
    session_factory: async_sessionmaker[AsyncSession], usage: LlmUsage
) -> None:
    """
    Store the accounting row of one LLM call in its own transaction.

    It never raises: losing a cost record must not fail the call it describes.

    :param session_factory: factory of short, independent sessions.
    :param usage: data reported by the LLM client.
    """
    try:
        async with session_factory() as session:
            await LlmCallDAO(session).create(
                purpose=usage.purpose,
                model=usage.model,
                tokens_in=usage.tokens_in,
                tokens_out=usage.tokens_out,
                cost=Decimal(str(usage.cost or 0)),
                latency_ms=usage.latency_ms,
                family_id=usage.family_id,
                ref_id=usage.ref_id,
            )
            await session.commit()
    except Exception:
        logger.exception("cannot record LLM usage for {}", usage.purpose)

from sqlalchemy import text
from sqlmodel.ext.asyncio.session import AsyncSession


async def test_vector_extension_installed(dbsession: AsyncSession) -> None:
    """The pgvector extension is available in the test database."""
    result = await dbsession.exec(
        text("select extname from pg_extension where extname='vector'")
    )
    assert result.scalar_one() == "vector"

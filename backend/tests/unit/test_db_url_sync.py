from app.config.settings import DatabaseSettings


def test_db_url_sync_uses_a_sync_driver_with_the_same_target() -> None:
    """Alembic gets a psycopg URL that points at the same database."""
    cfg = DatabaseSettings(
        db_host="db", db_port=5433, db_user="u", db_pass="p", db_base="b"
    )

    assert str(cfg.db_url_sync) == "postgresql+psycopg://u:p@db:5433/b"
    assert str(cfg.db_url).startswith("postgresql+asyncpg://")

from pathlib import Path

from app.config.settings import Settings


def test_settings_ignore_compose_only_keys(tmp_path: Path) -> None:
    """The env file is shared with Postgres and Redis, whose keys are not ours."""
    env_file = tmp_path / ".env"
    env_file.write_text(
        "POSTGRES_USER=gamayun\nGAMAYUN_DB_DATA_PATH=/data/db\nUNRELATED=1\n"
    )

    Settings(_env_file=env_file)

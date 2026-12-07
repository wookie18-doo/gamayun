from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

from app.db.sql.models.exercise import ExerciseMedia

_ROOT = Path(__file__).resolve().parents[2]


def test_a_picture_is_a_condition_picture_by_default() -> None:
    """Only pictures uploaded as an answer carry the flag."""
    media = ExerciseMedia(exercise_id=None, storage_key="k", mime="image/png")  # type: ignore[arg-type]

    assert media.is_answer is False


def test_the_flag_column_is_not_null_with_a_server_default() -> None:
    """Existing rows must become condition pictures when the column is added."""
    column = ExerciseMedia.__table__.c.is_answer  # type: ignore[attr-defined]

    assert column.nullable is False
    assert column.server_default is not None
    assert "false" in str(column.server_default.arg).lower()


def test_migrations_keep_a_single_head_that_adds_the_flag() -> None:
    """The history stays linear and the newest revision adds the column."""
    config = Config(str(_ROOT / "alembic.ini"))
    config.set_main_option(
        "script_location", str(_ROOT / "app" / "db" / "sql" / "migrations")
    )
    script = ScriptDirectory.from_config(config)

    heads = script.get_heads()
    revision = script.get_revision(heads[0])

    assert len(heads) == 1
    assert revision is not None
    assert "is_answer" in Path(revision.path).read_text()

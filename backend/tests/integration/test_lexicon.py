from pathlib import Path

from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.lexicon_query import LexiconQuery
from app.db.sql.models.enums import Language
from app.services.language.import_lexicon import import_lexicon
from app.services.language.lexicons import CombinedLexicon, DbLexicon
from tests.fakes import FakeLexicon, StaticSessionFactory

ROWS = (
    "mleko\tmleko\tN\n"
    "mleka\tmleko\tN\n"
    "mesto\tmesto\tN\n"
    "met\tmet\tN\n"
    "elk\telk\tN\n"
    "mleko\tmleko\tN\n"
)


async def _loaded(session: AsyncSession, tmp_path: Path) -> DbLexicon:
    path = tmp_path / "sl.tsv"
    path.write_text(ROWS, encoding="utf-8")
    assert await import_lexicon(session, Language.SL, path) == 5
    return DbLexicon(Language.SL, StaticSessionFactory(session))  # type: ignore[arg-type]


async def test_import_replaces_the_dictionary(
    dbsession: AsyncSession, tmp_path: Path
) -> None:
    """A second import replaces the first one."""
    await _loaded(dbsession, tmp_path)
    queries = LexiconQuery(dbsession)
    assert await queries.count(Language.SL) == 5
    other = tmp_path / "again.tsv"
    other.write_text("hiša\thiša\tN\n", encoding="utf-8")
    assert await import_lexicon(dbsession, Language.SL, other) == 1
    assert await queries.count(Language.SL) == 1
    assert await queries.count(Language.RU) == 0


async def test_db_lexicon_checks_forms_and_lemmas(
    dbsession: AsyncSession, tmp_path: Path
) -> None:
    """Forms and lemmas are read back; only a lemma is an initial form."""
    lexicon = await _loaded(dbsession, tmp_path)
    assert await lexicon.is_word("mleka") is True
    assert await lexicon.is_word("nope") is False
    assert await lexicon.lemmas("mleka") == {"mleko"}
    assert await lexicon.is_initial_form("mleko") is True
    assert await lexicon.is_initial_form("mleka") is False


async def test_db_lexicon_lists_words_from_letters(
    dbsession: AsyncSession, tmp_path: Path
) -> None:
    """Only lemmas buildable from the letters, within the letter counts, are listed."""
    lexicon = await _loaded(dbsession, tmp_path)
    found = await lexicon.words_from_letters("mleko", 3)
    assert found == {"mleko", "elk"}
    assert await lexicon.words_from_letters("mleko", 4) == {"mleko"}
    assert await lexicon.words_from_letters("mesto", 3) == {"mesto", "met"}


async def test_combined_lexicon_checks_with_one_and_lists_with_the_other(
    dbsession: AsyncSession, tmp_path: Path
) -> None:
    """The checker's verdict filters what the enumerator finds."""
    database = await _loaded(dbsession, tmp_path)
    checker = FakeLexicon("sl", ["mleko", "met"])
    combined = CombinedLexicon(checker, database)
    assert await combined.words_from_letters("mleko", 3) == {"mleko"}
    assert await combined.is_word("mleko") is True
    assert await combined.is_initial_form("elk") is False

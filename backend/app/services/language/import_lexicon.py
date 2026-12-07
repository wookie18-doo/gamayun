"""Load a dictionary into ``lexicon_form``.

Usage: ``python -m app.services.language.import_lexicon <language> <file.tsv>``.
The file has tab-separated columns ``form``, ``lemma`` and optional ``pos``;
for Sloleks convert the distribution to this shape first.
"""

import asyncio
import sys
from pathlib import Path

from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.lexicon_query import LexiconQuery
from app.db.sql.db import create_db_engine, create_session_factory
from app.db.sql.models.enums import Language

_MAX_LENGTH = 100


def parse_tsv(text: str) -> list[tuple[str, str, str | None]]:
    """
    Parse tab-separated dictionary rows.

    Rows with fewer than two columns or too long words are skipped; forms and
    lemmas are lowercased and duplicates removed.

    :param text: file content.
    :return: ``(form, lemma, pos)`` triples.
    """
    seen: set[tuple[str, str]] = set()
    rows: list[tuple[str, str, str | None]] = []
    for line in text.splitlines():
        parts = line.rstrip("\n").split("\t")
        if len(parts) < 2 or line.startswith("#"):
            continue
        form, lemma = parts[0].strip().lower(), parts[1].strip().lower()
        pos = parts[2].strip()[:20] if len(parts) > 2 and parts[2].strip() else None
        if not form or not lemma or max(len(form), len(lemma)) > _MAX_LENGTH:
            continue
        if (form, lemma) in seen:
            continue
        seen.add((form, lemma))
        rows.append((form, lemma, pos))
    return rows


async def import_lexicon(session: AsyncSession, language: Language, path: Path) -> int:
    """
    Replace the dictionary of a language with the contents of a file.

    :param session: session to write with; the caller commits.
    :param language: dictionary language.
    :param path: tab-separated file.
    :return: number of rows stored.
    """
    rows = parse_tsv(path.read_text(encoding="utf-8"))
    return await LexiconQuery(session).replace(language, rows)


async def main(argv: list[str]) -> int:
    """
    Run the import from the command line.

    :param argv: ``[language, path]``.
    :return: process exit code.
    """
    if len(argv) != 2:  # noqa: PLR2004
        sys.stderr.write(__doc__ or "")
        return 2
    engine = create_db_engine()
    factory = create_session_factory(engine)
    try:
        async with factory() as session:
            count = await import_lexicon(session, Language(argv[0]), Path(argv[1]))
            await session.commit()
    finally:
        await engine.dispose()
    sys.stdout.write(f"imported {count} rows\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1:])))

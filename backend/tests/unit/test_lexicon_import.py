from app.services.language.import_lexicon import parse_tsv


def test_parse_tsv_lowercases_and_deduplicates() -> None:
    """Rows are lowercased, duplicates and short or commented rows dropped."""
    text = (
        "# comment\n"
        "Mleko\tmleko\tN\n"
        "mleka\tMleko\tN\n"
        "mleko\tmleko\tN\n"
        "broken\n"
        "\tlemma\n"
        f"{'x' * 101}\tx\n"
        "hiša\thiša\n"
    )
    assert parse_tsv(text) == [
        ("mleko", "mleko", "N"),
        ("mleka", "mleko", "N"),
        ("hiša", "hiša", None),
    ]
